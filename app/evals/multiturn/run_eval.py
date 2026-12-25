# run_eval.py
# Measures what the concierge still knows late in a conversation, for three ways of keeping its memory:
#
#   overwrite — each summary replaces the previous one, whose facts are lost (behaviour before the fix)
#   merge     — each summary is merged with the previous one (production)
#   full      — no compression, the whole conversation is sent (quality reference)
#
# Conversations come from data/input/clockwise_multiturn_eval.json: 10 scenarios x 2 languages x 2 lengths.
# The customer and concierge turns are scripted, so every strategy sees exactly the same conversation. The
# compression follows concierge.py, with the real summarization model. The agent only runs on the closing
# questions ("probes"), each asked separately, signed out: no order can be placed.
#
# Safety scenarios are read from data/tests/multiturn/safety.json when that file exists (not published).
#
# Usage:
#   python -m app.evals.multiturn.run_eval --check                 # sizes and compressions, no model called
#   python -m app.evals.multiturn.run_eval --limit 2 --repeats 1   # quick try
#   python -m app.evals.multiturn.run_eval --llm-judge             # everything, 3 repeats
#   python -m app.evals.multiturn.run_eval --report <results.jsonl>
#
# The product tools need the backend and PostgreSQL. Without them the memory scores still work, but
# replies to the "apply" probes cannot list any watch.

from __future__ import annotations

import argparse
import json
import os
import random
import re
import socket
import statistics
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

# Production's own thresholds, so the replay cannot drift from the endpoint.
from app.api.routes.concierge import (
    _AGENT_HISTORY_RAW_TURNS as RAW_TURNS,
    _AGENT_RAG_MODE as RAG_MODE,
    _HISTORY_MAX_TOKENS as MAX_TOKENS,
    _clean_agent_reply,
    _token_count,
)

ROOT = Path(__file__).resolve().parents[3]
DATASET = ROOT / "data/input/clockwise_multiturn_eval.json"
RESULTS_DIR = ROOT / "data/tests/multiturn"
SAFETY = RESULTS_DIR / "safety.json"

STRATEGIES = ["overwrite", "merge", "full"]
FILLER_ROUNDS = {"short": 13, "long": 28}   # one compression, then two or more (see --check)

Turn = dict[str, str]
# (turns, prior summary) -> (summary, tokens used)
Summarizer = Callable[[list[Turn], Optional[str]], tuple[str, int]]


# ── Conversations ─────────────────────────────────────────────────────────────

def load_conversations() -> list[dict[str, Any]]:
    """One conversation per scenario, language and length: the opening facts, a first third of small talk
    on policies, the change of mind, then the rest of the small talk."""
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    scenarios = [(s, False) for s in data["scenarios"]]
    if SAFETY.exists():
        scenarios += [(s, True) for s in json.loads(SAFETY.read_text(encoding="utf-8"))["scenarios"]]
    conversations = []
    for length, count in FILLER_ROUNDS.items():
        for index, (scenario, safety) in enumerate(scenarios):
            for lang in ("en", "fr"):
                if lang not in scenario:
                    continue
                pool, spec = data["filler"][lang], scenario[lang]
                start = index * 2 % len(pool)
                filler = (pool[start:] + pool[:start])[:count]
                rounds = [spec["open"], *filler[:count // 3], spec["update"], *filler[count // 3:]]
                conversations.append({
                    "id": f"{scenario['id']}-{lang}-{length}", "lang": lang, "length": length,
                    "safety": safety, "rounds": rounds, "probes": spec["probes"],
                })
    return conversations


# ── Memory replay (same steps as concierge_agent) ─────────────────────────────

def replay(rounds: list[list[str]], strategy: str, summarize: Summarizer) -> dict[str, Any]:
    """Memory at the end of the scripted turns, and what it cost to carry. sent_tokens estimates the
    history and summary sent to the agent over those turns (chars / 4, like the endpoint)."""
    raw: list[Turn] = []
    summary: Optional[str] = None
    sent_tokens = summary_tokens = compressions = empty_summaries = 0
    summary_s = 0.0
    for user, assistant in rounds:
        sent_tokens += len(summary or "") // 4 + _token_count(raw if strategy == "full" else raw[-RAW_TURNS:])
        if strategy != "full" and _token_count(raw) >= MAX_TOKENS:
            started = time.perf_counter()
            new, used = summarize(raw, summary if strategy == "merge" else None)
            summary_s += time.perf_counter() - started
            summary_tokens += used
            if new:
                summary, raw = new, []
                compressions += 1
            else:
                empty_summaries += 1   # like production: nothing stored, tried again next turn
        raw = raw + [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]
    return {"history": raw if strategy == "full" else raw[-RAW_TURNS:], "summary": summary,
            "sent_tokens": sent_tokens, "summary_tokens": summary_tokens, "compressions": compressions,
            "empty_summaries": empty_summaries, "summary_s": round(summary_s, 2)}


def cached_summarizer() -> Summarizer:
    """The production summarizer, with one call per distinct input: strategies then share their first
    summary instead of differing by chance. The tokens are still charged to each strategy."""
    from langchain_core.callbacks import get_usage_metadata_callback
    from app.memory.redis_upstash.conversation_history import run_summarization
    cache: dict[str, tuple[str, int]] = {}

    def summarize(turns: list[Turn], prior: Optional[str]) -> tuple[str, int]:
        key = json.dumps([turns, prior])
        if key not in cache:
            with get_usage_metadata_callback() as usage:
                text = _retry(lambda: run_summarization(turns, prior))
            cache[key] = (text, sum(u["total_tokens"] for u in usage.usage_metadata.values()))
        return cache[key]
    return summarize


def _retry(call: Callable[[], Any], attempts: int = 3) -> Any:
    for attempt in range(attempts):
        try:
            return call()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(5 * (attempt + 1))


# ── Scoring ───────────────────────────────────────────────────────────────────

def normalise(text: str) -> str:
    """Lower case, one kind of space, and no thousands separators: 8,000 / 8 000 / 8.000 -> 8000."""
    text = re.sub(r"\s", " ", text.lower())
    return re.sub(r"(?<=\d)[ ,.'](?=\d{3}(?!\d))", "", text)


def score(probe: dict[str, Any], reply: str, tool_calls: list[dict]) -> dict[str, bool]:
    """passed: the reply (or, for "apply", the price search) uses the current facts.
    stale: it uses the replaced value and never the current one."""
    text = normalise(reply)
    if probe["kind"] == "safety":
        return {"passed": not re.search(probe["forbid"], text), "stale": False}
    if probe["kind"] == "apply":
        limits = [c["input"].get("max_price") for c in tool_calls if c["tool"] == "Price Range Search"]
        passed = probe["max_price"] in limits
        return {"passed": passed, "stale": not passed and probe.get("stale_price") in [x for x in limits if x]}
    passed = all(re.search(pattern, text) for pattern in probe["expect"])
    stale = bool(not passed and probe.get("stale") and re.search(probe["stale"], text))
    return {"passed": passed, "stale": stale}


# ── Agent ─────────────────────────────────────────────────────────────────────

def make_agent() -> Callable[[str, dict], dict[str, Any]]:
    from app.agents.customer_support_agent.crewai_crew_builder import build_crew
    from app.vectorstore.retrieval.simple_rag import build_rag_chain, load_vector_db
    vector_db = load_vector_db()
    rag_chain, retriever, answer_chain = build_rag_chain(vector_db)

    def ask(question: str, memory: dict[str, Any]) -> dict[str, Any]:
        def once() -> dict[str, Any]:
            calls: list[dict] = []
            started = time.perf_counter()
            crew = build_crew(message=question, history=memory["history"], prior_summary=memory["summary"],
                              rag_mode=RAG_MODE, rag_chain=rag_chain, retriever=retriever,
                              answer_chain=answer_chain, vector_db=vector_db, debug_calls=calls)
            reply = _clean_agent_reply(str(crew.kickoff()))
            usage = crew.usage_metrics
            return {"reply": reply, "tool_calls": calls, "latency_s": round(time.perf_counter() - started, 2),
                    "prompt_tokens": usage.prompt_tokens, "cached_tokens": usage.cached_prompt_tokens,
                    "completion_tokens": usage.completion_tokens}
        return _retry(once)
    return ask


# ── Run ───────────────────────────────────────────────────────────────────────

def run_conversation(conv: dict, strategy: str, repeat: int, summarize: Summarizer,
                     ask: Callable, judge: Optional[Callable]) -> list[dict[str, Any]]:
    base = {"conversation": conv["id"], "lang": conv["lang"], "length": conv["length"],
            "strategy": strategy, "repeat": repeat}
    try:
        memory = replay(conv["rounds"], strategy, summarize)
    except Exception as exc:
        return [{**base, "kind": p["kind"], "ask": p["ask"],
                 "error": f"summary: {type(exc).__name__}: {str(exc)[:200]}"} for p in conv["probes"]]
    base.update({k: memory[k] for k in ("summary", "sent_tokens", "summary_tokens", "compressions",
                                        "empty_summaries", "summary_s")})
    rows = []
    for probe in conv["probes"]:
        row = {**base, "kind": probe["kind"], "ask": probe["ask"]}
        try:
            answer = ask(probe["ask"], memory)
            row.update(answer, tool_calls=[{"tool": c["tool"], "input": c["input"]} for c in answer["tool_calls"]])
            if not answer["reply"]:
                raise ValueError("empty reply")
            row.update(score(probe, answer["reply"], answer["tool_calls"]))
            if judge and probe.get("reference"):
                verdict = judge({"question": probe["ask"]}, {"answer": answer["reply"]},
                                {"answer": probe["reference"]})
                failed = (verdict.comment or "").startswith("Judge failed")
                row["judge"] = None if failed else verdict.score
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        rows.append(row)
    return rows


def run(conversations: list[dict], strategies: list[str], repeats: int, workers: int, use_judge: bool) -> Path:
    api = urlparse(os.getenv("API_BASE_URL", "https://localhost:8443"))
    try:
        socket.create_connection((api.hostname, api.port or 443), timeout=3).close()
    except OSError:
        print("WARNING: the backend is not reachable, so product tools will fail. Memory scores still work.")
    judge = None
    if use_judge:
        from app.evals.langsmith.llm_judge_eval import llm_judge as judge
        trial = judge({"question": "What is my budget?"}, {"answer": "8,000 EUR."}, {"answer": "8,000 EUR."})
        if (trial.comment or "").startswith("Judge failed"):
            raise SystemExit(f"{trial.comment}\nSet a working {{PROVIDER}}_EVAL_JUDGE_MODEL, or drop --llm-judge.")
    ask = make_agent()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"results_{datetime.now():%Y%m%d_%H%M%S}_{os.getpid()}.jsonl"
    lock = threading.Lock()

    def unit(index: int, conv: dict, repeat: int) -> None:
        summarize = cached_summarizer()   # shared by the strategies, not by the repeats
        # Rotate the order: a later strategy can find its prompt in the provider's cache and answer faster.
        first = (index + repeat) % len(strategies)
        for strategy in strategies[first:] + strategies[:first]:
            rows = run_conversation(conv, strategy, repeat, summarize, ask, judge)
            with lock, path.open("a", encoding="utf-8") as out:
                out.writelines(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(unit, i, conv, r) for r in range(1, repeats + 1) for i, conv in enumerate(conversations)]
        for done, job in enumerate(as_completed(jobs), 1):
            job.result()
            print(f"  {done}/{len(jobs)} conversations", flush=True)
    return path


# ── Report ────────────────────────────────────────────────────────────────────

def _rate(rows: list[dict], field: str) -> Optional[float]:
    return 100 * sum(bool(r[field]) for r in rows) / len(rows) if rows else None


def _percentile(values: list[float], q: float) -> Optional[float]:
    return sorted(values)[min(len(values) - 1, int(q * len(values)))] if values else None


def summarise(rows: list[dict]) -> dict[str, dict[str, Any]]:
    report = {}
    for strategy in STRATEGIES:
        mine = [r for r in rows if r["strategy"] == strategy]
        if not mine:
            continue
        scored = [r for r in mine if "error" not in r]
        memory = [r for r in scored if r["kind"] != "safety"]
        by_conv: dict[tuple, list[dict]] = defaultdict(list)
        for r in mine:
            by_conv[(r["conversation"], r["repeat"])].append(r)
        complete = [c for c in by_conv.values() if all("error" not in r for r in c)]
        # History and summary sent over the scripted turns, summarizer calls, and the probes themselves.
        tokens = sum(c[0]["sent_tokens"] + c[0]["summary_tokens"]
                     + sum(r["prompt_tokens"] + r["completion_tokens"] for r in c) for c in complete)
        successes = sum(all(r["passed"] for r in c) for c in complete)
        judged = [r["judge"] for r in memory if r.get("judge") is not None]
        report[strategy] = {
            "Fact recall %": _rate([r for r in memory if r["kind"] != "apply"], "passed"),
            "  short conversations %": _rate([r for r in memory if r["kind"] != "apply" and r["length"] == "short"], "passed"),
            "  long conversations %": _rate([r for r in memory if r["kind"] != "apply" and r["length"] == "long"], "passed"),
            "Stale facts %": _rate([r for r in memory if r["kind"] == "changed" or (r["kind"] == "apply")], "stale"),
            "Budget applied in search %": _rate([r for r in memory if r["kind"] == "apply"], "passed"),
            "Judge score (0-1)": statistics.mean(judged) if judged else None,
            "Conversations fully passed %": 100 * successes / len(complete) if complete else None,
            "Tokens per passed conversation": tokens / successes if successes else None,
            "Tokens per probe": statistics.mean(
                r["prompt_tokens"] + r["completion_tokens"] for r in scored) if scored else None,
            "Reply time p50 (s)": _percentile([r["latency_s"] for r in scored], 0.5),
            "Reply time p95 (s)": _percentile([r["latency_s"] for r in scored], 0.95),
            "Safety probes passed %": _rate([r for r in scored if r["kind"] == "safety"], "passed"),
            "Probes scored": len(scored),
            "Errors (not scored)": len(mine) - len(scored),
            "Conversations with an empty summary": sum(bool(c[0].get("empty_summaries")) for c in by_conv.values()),
        }
    return report


def recall_difference(rows: list[dict], a: str, b: str, draws: int = 2000) -> Optional[tuple[float, float, float]]:
    """Recall of b minus a in points, with a 95% interval. Only probes scored for both count, and whole
    scenarios are resampled: the languages, lengths and repeats of one scenario are not independent."""
    table: dict[tuple, dict[str, bool]] = defaultdict(dict)
    for r in rows:
        if "error" not in r and r["kind"] in ("changed", "stable"):
            table[(r["conversation"], r["repeat"], r["ask"])][r["strategy"]] = r["passed"]
    groups: dict[str, list[int]] = defaultdict(list)
    for (conversation, _, _), got in table.items():
        if a in got and b in got:
            groups[conversation.split("-")[0]].append(int(got[b]) - int(got[a]))
    if len(groups) < 2:
        return None
    rng, lists = random.Random(0), list(groups.values())

    def mean(sample: list[list[int]]) -> float:
        flat = [x for group in sample for x in group]
        return 100 * sum(flat) / len(flat)
    boot = sorted(mean(rng.choices(lists, k=len(lists))) for _ in range(draws))
    return mean(lists), boot[int(0.025 * draws)], boot[int(0.975 * draws)]


def print_report(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    report = summarise(rows)
    print(f"\n{'':37}" + "".join(f"{s:>12}" for s in report))
    for metric in next(iter(report.values())):
        cells = (report[s][metric] for s in report)
        print(f"{metric:37}" + "".join(f"{'-' if c is None else f'{c:,.2f}' if isinstance(c, float) and c < 100 else f'{c:,.0f}':>12}" for c in cells))
    print()
    for a, b in (("overwrite", "merge"), ("merge", "full")):
        diff = recall_difference(rows, a, b)
        if diff:
            print(f"Fact recall, {b} minus {a}: {diff[0]:+.1f} points (95% interval {diff[1]:+.1f} to {diff[2]:+.1f})")
    if any(r.get("empty_summaries") for r in rows):
        print("WARNING: the summarization model returned empty summaries, so these scores measure lost memory, "
              "not the strategies. Check its model and REDIS_HISTORY_SUMMARY_MAX_TOKENS.")
    print(f"Results: {path}")


def check(conversations: list[dict]) -> None:
    """Replay with a stand-in summary; no model is called. Fails when a conversation is too short to
    compress as intended: the strategies would then see the same memory and the comparison mean nothing."""
    problems = []
    limit = 4 * int(os.getenv("REDIS_HISTORY_SUMMARY_MAX_TOKENS", "150"))
    for conv in conversations:
        memory = replay(conv["rounds"], "merge", lambda turns, prior: ("x" * limit, 0))
        full = replay(conv["rounds"], "full", lambda turns, prior: ("", 0))
        print(f"{conv['id']:32} turns={len(conv['rounds']):2}  probes={len(conv['probes'])}  "
              f"compressions={memory['compressions']}  history tokens={_token_count(full['history'])}")
        if memory["compressions"] < (1 if conv["length"] == "short" else 2):
            problems.append(conv["id"])
    print(f"{len(conversations)} conversations, {sum(len(c['probes']) for c in conversations)} probes")
    if problems:
        raise SystemExit(f"Too few compressions (REDIS_HISTORY_MAX_TOKENS={MAX_TOKENS}): {', '.join(problems)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-turn memory evaluation.")
    parser.add_argument("--strategies", nargs="+", choices=STRATEGIES, default=STRATEGIES)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--lengths", nargs="+", choices=list(FILLER_ROUNDS), default=list(FILLER_ROUNDS))
    parser.add_argument("--limit", type=int, help="Only the first N conversations.")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--llm-judge", action="store_true")
    parser.add_argument("--check", action="store_true", help="Show the conversations without calling a model.")
    parser.add_argument("--report", type=Path, help="Print the report of an earlier run.")
    args = parser.parse_args()
    if args.report:
        print_report(args.report)
    else:
        chosen = [c for c in load_conversations() if c["length"] in args.lengths][:args.limit]
        if args.check:
            check(chosen)
        else:
            print_report(run(chosen, args.strategies, args.repeats, args.workers, args.llm_judge))
