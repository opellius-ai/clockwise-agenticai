# run_eval.py
# Runs the Clockwise concierge agent against the golden dataset in LangSmith,
# once per RAG mode (simple / hyde / multi_query), producing one experiment per mode.
#
# Prerequisites:
#   1. Golden dataset already uploaded to LangSmith
#      (run create_dataset.py first).
#   2. LANGSMITH_TRACING=true, LANGSMITH_API_KEY, LANGSMITH_DATASET_NAME set in .env.
#
# Usage:
#   python -m app.evals.langsmith.run_eval
#   python -m app.evals.langsmith.run_eval --modes hyde multi_query

from __future__ import annotations

import argparse
import functools
import os

from dotenv import load_dotenv

load_dotenv()

from langsmith import evaluate
from langsmith.evaluation import EvaluationResult

from app.evals.langsmith.target_app import make_target
from app.evals.langsmith.evaluators import (
    concise_answer,
    keyword_overlap,
    no_markdown_artifacts,
)
from app.evals.langsmith.llm_judge_eval import llm_judge, faithfulness_evaluator

_BASE_DATASET_NAME = os.getenv("LANGSMITH_DATASET_NAME", "clockwise-golden-dataset")
ALL_RAG_MODES      = ["simple", "hyde", "multi_query"]

# Model identifiers surfaced in LangSmith experiment metadata.
# Respect AGENT_LLM_PROVIDER override; fall back to LLM_PROVIDER.
def _resolve_agent_model() -> str:
    provider = (os.getenv("AGENT_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")).lower()
    model_env = {
        "ollama":    "OLLAMA_CHAT_MODEL",
        "openai":    "OPENAI_CHAT_MODEL",
        "anthropic": "ANTHROPIC_CHAT_MODEL",
        "mistral":   "MISTRAL_CHAT_MODEL",
    }
    model = os.getenv(model_env.get(provider, "OLLAMA_CHAT_MODEL"), "")
    return f"{provider}/{model}".strip("/")

_AGENT_MODEL    = _resolve_agent_model()
_JUDGE_PROVIDER = (
    os.getenv("EVAL_JUDGE_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")
).lower()
_JUDGE_MODEL    = os.getenv(
    {"openai": "OPENAI_EVAL_JUDGE_MODEL", "anthropic": "ANTHROPIC_EVAL_JUDGE_MODEL",
     "mistral": "MISTRAL_EVAL_JUDGE_MODEL", "ollama": "OLLAMA_EVAL_JUDGE_MODEL"}.get(
        _JUDGE_PROVIDER, ""), "")

# Project name: LANGSMITH_PROJECT env var takes precedence; otherwise derived from agent model
# so each model gets its own project in LangSmith automatically.
_safe_agent = _AGENT_MODEL.replace("/", "-").replace(":", "-").replace(".", "-")
_PROJECT_NAME = os.getenv("LANGSMITH_PROJECT") or f"clockwise-{_safe_agent}"
os.environ["LANGSMITH_PROJECT"] = _PROJECT_NAME

_HEURISTIC_EVALUATORS = [keyword_overlap, concise_answer, no_markdown_artifacts]


def _dataset_name(mode: str) -> str:
    return f"{mode}-{_BASE_DATASET_NAME}"


def _inject_mode(result: dict | EvaluationResult, mode: str) -> EvaluationResult:
    """Attach rag_mode to every evaluator result so it appears in LangSmith score metadata."""
    if isinstance(result, EvaluationResult):
        existing = result.metadata or {}
        return EvaluationResult(
            key=result.key,
            score=result.score,
            value=result.value,
            comment=result.comment,
            metadata={**existing, "rag_mode": mode},
        )
    # plain dict returned by heuristic evaluators
    r = dict(result)
    existing = r.pop("metadata", {}) or {}
    return EvaluationResult(**r, metadata={**existing, "rag_mode": mode})


def _tag_evaluators(evaluators: list, mode: str) -> list:
    """
    Wrap each evaluator so that:
    - __name__ includes the RAG mode (shown in LangSmith trace name)
    - every result carries rag_mode in its metadata (shown in score detail)
    functools.wraps preserves __wrapped__ so inspect.signature() resolves
    the original parameter names — required by LangSmith's evaluator resolver.
    """
    tagged = []
    for fn in evaluators:
        @functools.wraps(fn)
        def _ev(*args, _fn=fn, _mode=mode, **kwargs):
            return _inject_mode(_fn(*args, **kwargs), _mode)
        _ev.__name__ = f"{fn.__name__} [{mode}]"
        tagged.append(_ev)
    return tagged


def run_eval(modes: list[str], use_llm_judge: bool = False) -> None:
    llm_evaluators = []
    if use_llm_judge:
        llm_evaluators = [llm_judge, faithfulness_evaluator]
    base_evaluators = _HEURISTIC_EVALUATORS + llm_evaluators

    for mode in modes:
        dataset_name = _dataset_name(mode)
        evaluators   = _tag_evaluators(base_evaluators, mode)
        print(f"\n{'='*60}")
        print(f"Running evaluation — RAG mode: {mode}")
        print(f"Project:      {_PROJECT_NAME}")
        print(f"Agent model:  {_AGENT_MODEL}")
        print(f"Judge model:  {_JUDGE_PROVIDER}/{_JUDGE_MODEL} (llm_judge + faithfulness)" if use_llm_judge else "Judge model:  disabled")
        print(f"Dataset:      {dataset_name}")
        print(f"{'='*60}")

        results = evaluate(
            make_target(mode),
            data=dataset_name,
            evaluators=evaluators,
            experiment_prefix=f"clockwise-{mode}-{_safe_agent}",
            description=f"RAG mode: {mode} | Agent: {_AGENT_MODEL}" + (f" | Judge: {_JUDGE_PROVIDER}/{_JUDGE_MODEL}" if use_llm_judge else ""),
            metadata={
                "rag_mode":       mode,
                "agent_model":    _AGENT_MODEL,
                "judge_enabled":  use_llm_judge,
                "judge_provider": _JUDGE_PROVIDER if use_llm_judge else None,
                "judge_model":    _JUDGE_MODEL    if use_llm_judge else None,
            },
        )

        print(f"\n[{mode}] Experiment complete.")
        print(f"  Results summary: {results}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run LangSmith eval for one or more RAG modes."
    )
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=ALL_RAG_MODES,
        default=ALL_RAG_MODES,
        help="RAG modes to evaluate (default: all three).",
    )
    parser.add_argument(
        "--llm-judge",
        action="store_true",
        default=False,
        help="Add LLM-as-judge scoring on top of heuristic evaluators.",
    )
    args = parser.parse_args()
    run_eval(args.modes, use_llm_judge=args.llm_judge)
