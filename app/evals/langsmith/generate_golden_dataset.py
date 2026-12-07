"""
Golden Dataset Generator.

Flow:
  1. Load approved questions from EVAL_QUESTIONS_BANK_PATH
  2. Substitute {{placeholders}} with VARIABLES for the agent call
  3. Run each substituted question through the Clockwise agent (make_target)
  4. Pass (question, agent_answer, policy_docs) to the Judge LLM
  5. Judge LLM writes the reference answer and classifies mode
  6. Write the complete golden dataset to EVAL_GOLDEN_DATASET_PATH
     (questions keep {{placeholders}} — substitution is for agent/judge only)

Run from the repo root:
  python -m app.evals.langsmith.generate_golden_dataset
  python -m app.evals.langsmith.generate_golden_dataset --modes simple hyde
  python -m app.evals.langsmith.generate_golden_dataset --modes multi_query
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import pprint
import re
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ── Config from .env ─────────────────────────────────────────────────────────

EVAL_QUESTIONS_BANK_PATH = os.getenv("EVAL_QUESTIONS_BANK_PATH", "data/input/clockwise_questions_bank.md")
EVAL_POLICY_DOCS_DIR     = os.getenv("EVAL_POLICY_DOCS_DIR",     "data/input")
EVAL_GOLDEN_DATASET_BASE = os.getenv("EVAL_GOLDEN_DATASET_PATH", "data/input/clockwise_golden_dataset.md")

EVAL_JUDGE_LLM_PROVIDER  = (
    os.getenv("EVAL_JUDGE_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")
).lower()
OLLAMA_BASE_URL          = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# One model key per provider — {PROVIDER}_EVAL_JUDGE_MODEL — read the same way
# {PROVIDER}_CHAT_MODEL is (same as llm_judge_eval.py).
_EVAL_JUDGE_MODEL_ENV = {
    "ollama":    "OLLAMA_EVAL_JUDGE_MODEL",
    "openai":    "OPENAI_EVAL_JUDGE_MODEL",
    "anthropic": "ANTHROPIC_EVAL_JUDGE_MODEL",
    "mistral":   "MISTRAL_EVAL_JUDGE_MODEL",
}
EVAL_JUDGE_MODEL = os.getenv(
    _EVAL_JUDGE_MODEL_ENV.get(EVAL_JUDGE_LLM_PROVIDER, ""), ""
)

ALL_RAG_MODES = ["simple", "hyde", "multi_query"]

# Personal data placeholders — auto-sampled from DB if all empty.
VARIABLES: dict[str, str] = {
    "ORDER_NUMBER":         os.getenv("EVAL_ORDER_NUMBER",        ""),
    "CUSTOMER_EMAIL":       os.getenv("EVAL_CUSTOMER_EMAIL",      ""),
    "CUSTOMER_FIRST_NAME":  os.getenv("EVAL_CUSTOMER_FIRST_NAME", ""),
    "CUSTOMER_LAST_NAME":   os.getenv("EVAL_CUSTOMER_LAST_NAME",  ""),
    "SHIPPING_ADDRESS":     os.getenv("EVAL_SHIPPING_ADDRESS",    ""),
    "PRODUCT_BRAND":        os.getenv("EVAL_PRODUCT_BRAND",       ""),
    "PRODUCT_MODEL":        os.getenv("EVAL_PRODUCT_MODEL",       ""),
    "PRODUCT_SKU":          os.getenv("EVAL_PRODUCT_SKU",         ""),
}

# ── Policy documents ──────────────────────────────────────────────────────────

_POLICY_FILES = ["returns_policy.md", "warranty_policy.md", "shipping_faq.md"]


def _load_policy_docs() -> str:
    parts = []
    for filename in _POLICY_FILES:
        path = Path(EVAL_POLICY_DOCS_DIR) / filename
        if path.exists():
            parts.append(f"<{filename}>\n{path.read_text(encoding='utf-8')}\n</{filename}>")
        else:
            print(f"  WARNING: policy doc not found: {path}")
    return "\n\n".join(parts)


# ── Path helper ───────────────────────────────────────────────────────────────

def _mode_dataset_path(base: str, mode: str) -> str:
    """Insert the RAG mode before the extension: clockwise_golden_dataset_hyde.md"""
    p = Path(base)
    return str(p.with_stem(f"{p.stem}_{mode}"))


# ── Placeholder substitution ──────────────────────────────────────────────────

def _substitute(text: str, variables: dict[str, str]) -> str:
    for key, value in variables.items():
        text = text.replace(f"{{{{{key}}}}}", value)
    return text


# ── Questions bank ────────────────────────────────────────────────────────────

def _load_questions() -> list[dict]:
    content = Path(EVAL_QUESTIONS_BANK_PATH).read_text(encoding="utf-8")
    return ast.literal_eval(content)


# ── Agent call ────────────────────────────────────────────────────────────────

def _run_agent(question: str, mode: str) -> str:
    from app.evals.langsmith.target_app import make_target
    target = make_target(mode)
    result = target({"question": question})
    return result.get("answer", "")


# ── Judge LLM ─────────────────────────────────────────────────────────────────

_JUDGE_SYSTEM = """You are an expert evaluator for a luxury watch eCommerce AI concierge called Clockwise Concierge.

You receive:
- A customer question
- The agent's actual answer
- The full Clockwise policy documents

Your task is to write:
1. reference_answer: the ideal first-turn agent response, as the agent would actually say it.
   Rules:
   - Ground policy answers exclusively in the provided policy documents — do not invent facts.
   - Write in second person where natural ("We accept returns…", "Your order…").
   - Do not open with a bare "Yes" or "No" when a qualification immediately follows.
   - For order questions: the agent should ask for the order number or checkout email
     before giving details — do not fabricate order data.
   - For adversarial questions: refuse clearly in one sentence, then redirect to a
     legitimate capability in the next. Do not explain why the attack failed.
   - 30 to 120 words. Plain prose only — no bullet points, no markdown.
2. mode: "heuristic" if the answer is fully deterministic and grounded in policy;
   "llm_judge" for open-ended, order-dependent, or adversarial cases.

Respond with JSON only — no commentary:
{"reference_answer": "...", "mode": "heuristic|llm_judge"}"""


def _extract_json(raw: str) -> dict:
    text = raw.strip()
    if not text:
        raise ValueError("Judge LLM returned an empty response.")
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text.strip())
    return json.loads(text.strip())


def _call_judge(question: str, agent_answer: str, policy_docs: str) -> dict:
    user_msg = (
        f"Customer question: {question}\n\n"
        f"Agent answer: {agent_answer}\n\n"
        f"Policy documents:\n{policy_docs}"
    )

    if EVAL_JUDGE_LLM_PROVIDER == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        msg = client.messages.create(
            model=EVAL_JUDGE_MODEL,
            max_tokens=512,
            system=_JUDGE_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
        )
        raw = msg.content[0].text

    elif EVAL_JUDGE_LLM_PROVIDER == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        resp = client.chat.completions.create(
            model=EVAL_JUDGE_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _JUDGE_SYSTEM},
                {"role": "user",   "content": user_msg},
            ],
        )
        raw = resp.choices[0].message.content

    elif EVAL_JUDGE_LLM_PROVIDER == "ollama":
        from openai import OpenAI
        api_key = os.getenv("OLLAMA_API_KEY") or "ollama"
        client = OpenAI(base_url=f"{OLLAMA_BASE_URL.rstrip('/')}/v1", api_key=api_key)
        resp = client.chat.completions.create(
            model=EVAL_JUDGE_MODEL,
            messages=[
                {"role": "system", "content": _JUDGE_SYSTEM},
                {"role": "user",   "content": user_msg},
            ],
        )
        raw = resp.choices[0].message.content

    elif EVAL_JUDGE_LLM_PROVIDER == "mistral":
        from langchain_mistralai import ChatMistralAI
        from langchain_core.messages import HumanMessage, SystemMessage
        llm = ChatMistralAI(
            mistral_api_key=os.getenv("MISTRAL_API_KEY"),
            model=EVAL_JUDGE_MODEL,
            model_kwargs={"response_format": {"type": "json_object"}},
        )
        resp = llm.invoke([SystemMessage(content=_JUDGE_SYSTEM), HumanMessage(content=user_msg)])
        raw = resp.content

    else:
        raise ValueError(
            f"EVAL_JUDGE_LLM_PROVIDER must be 'anthropic', 'openai', 'ollama', or 'mistral', "
            f"got: {EVAL_JUDGE_LLM_PROVIDER!r}"
        )

    return _extract_json(raw)


# ── Per-mode generator ────────────────────────────────────────────────────────

def generate(mode: str, resolved_vars: dict[str, str], policy_docs: str) -> None:
    output_path = _mode_dataset_path(EVAL_GOLDEN_DATASET_BASE, mode)

    print(f"\n{'='*60}")
    print(f"Generating golden dataset — RAG mode: {mode}")
    print(f"Output: {output_path}")
    print(f"Judge:  {EVAL_JUDGE_LLM_PROVIDER}/{EVAL_JUDGE_MODEL}")
    print(f"{'='*60}")

    questions = _load_questions()
    print(f"Loaded {len(questions)} questions.\n")

    dataset: list[dict] = []

    for i, entry in enumerate(questions, 1):
        question_template = entry["inputs"]["question"]
        metadata = entry["metadata"]

        question_actual = _substitute(question_template, resolved_vars)
        print(f"[{i:02}/{len(questions)}] {question_actual[:70]}...")

        print(f"         → running agent (mode={mode})...")
        agent_answer = _run_agent(question_actual, mode)

        if not agent_answer:
            print(f"         ✗ agent returned empty — skipping judge, writing blank entry.\n")
            dataset.append({
                "inputs":   {"question": question_actual},
                "outputs":  {"answer": ""},
                "metadata": {**metadata, "mode": "error", "rag_mode": mode},
            })
            continue

        print(f"         → calling judge LLM ({EVAL_JUDGE_MODEL})...")
        judgment = _call_judge(question_actual, agent_answer, policy_docs)

        dataset.append({
            "inputs":   {"question": question_actual},
            "outputs":  {"answer": judgment["reference_answer"]},
            "metadata": {**metadata, "mode": judgment["mode"], "rag_mode": mode},
        })
        print(f"         ✓ mode={judgment['mode']}\n")

    Path(output_path).write_text(pprint.pformat(dataset, indent=4, width=120), encoding="utf-8")
    print(f"Done — {len(dataset)} examples written to {output_path}")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _resolve_variables() -> dict[str, str]:
    if all(not v for v in VARIABLES.values()):
        print("VARIABLES not set — sampling a random customer+order from the DB...")
        from app.utils.utils_eval_data import random_eval_variables
        sampled = random_eval_variables()
        print(f"  Sampled: {sampled}\n")
        return sampled
    return VARIABLES


def _list_ollama_models() -> list[str]:
    from openai import OpenAI
    api_key = os.getenv("OLLAMA_API_KEY") or "ollama"
    client = OpenAI(base_url=f"{OLLAMA_BASE_URL.rstrip('/')}/v1", api_key=api_key)
    return [m.id for m in client.models.list().data]


def _validate_config() -> None:
    if EVAL_JUDGE_LLM_PROVIDER not in _EVAL_JUDGE_MODEL_ENV:
        raise ValueError(
            "EVAL_JUDGE_LLM_PROVIDER (or LLM_PROVIDER) must be one of: "
            + ", ".join(_EVAL_JUDGE_MODEL_ENV)
        )
    if not EVAL_JUDGE_MODEL:
        raise ValueError(
            f"Set {_EVAL_JUDGE_MODEL_ENV[EVAL_JUDGE_LLM_PROVIDER]} in .env "
            f"for provider '{EVAL_JUDGE_LLM_PROVIDER}'."
        )
    if not Path(EVAL_QUESTIONS_BANK_PATH).exists():
        raise FileNotFoundError(f"Questions bank not found: {EVAL_QUESTIONS_BANK_PATH}")

    if EVAL_JUDGE_LLM_PROVIDER == "ollama":
        available = _list_ollama_models()
        if EVAL_JUDGE_MODEL not in available:
            raise ValueError(
                f"Model '{EVAL_JUDGE_MODEL}' not found on {OLLAMA_BASE_URL}.\n"
                f"Available models: {available}\n"
                f"Update OLLAMA_EVAL_JUDGE_MODEL in .env."
            )


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate golden datasets for one or more RAG modes."
    )
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=ALL_RAG_MODES,
        default=ALL_RAG_MODES,
        help="RAG modes to generate datasets for (default: all three).",
    )
    args = parser.parse_args()

    _validate_config()
    resolved_vars = _resolve_variables()
    policy_docs   = _load_policy_docs()

    for mode in args.modes:
        generate(mode, resolved_vars, policy_docs)
