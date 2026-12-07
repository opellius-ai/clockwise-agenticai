# Wraps the Clockwise CrewAI concierge agent for LangSmith evaluation.
# Stateless single-turn: no Redis history, no session. Mirrors the /agent endpoint logic.

from __future__ import annotations

import os
import re
from dotenv import load_dotenv

load_dotenv()

from langsmith import traceable, get_current_run_tree

from app.vectorstore.retrieval.simple_rag import load_vector_db, build_rag_chain
from app.agents.customer_support_agent.crewai_crew_builder import build_crew

# USD per 1 M tokens — used to compute cost for CrewAI agent runs.
# LangSmith can't compute this itself because CrewAI/LiteLLM doesn't push
# token counts through LangChain callbacks.
_PRICING: dict[str, tuple[float, float]] = {
    # model_name: (input_per_1M, output_per_1M)
    "gpt-4.1":                    (2.00,  8.00),
    "gpt-4.1-mini":               (0.40,  1.60),
    "gpt-4o":                     (2.50, 10.00),
    "gpt-4o-mini":                (0.15,  0.60),
    "mistral-large-latest":       (2.00,  6.00),
    "mistral-large-2407":         (2.00,  6.00),
    "mistral-large-2512":         (2.00,  6.00),
    "mistral-small-latest":       (0.20,  0.60),
    "claude-sonnet-4-6":          (3.00, 15.00),
    "claude-opus-4-8":           (15.00, 75.00),
    "claude-haiku-4-5-20251001":  (0.80,  4.00),
}

def _agent_model_name() -> str:
    provider = (os.getenv("AGENT_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")).lower()
    env_map = {
        "openai":    "OPENAI_CHAT_MODEL",
        "anthropic": "ANTHROPIC_CHAT_MODEL",
        "mistral":   "MISTRAL_CHAT_MODEL",
        "ollama":    "OLLAMA_CHAT_MODEL",
    }
    return os.getenv(env_map.get(provider, "OLLAMA_CHAT_MODEL"), "")

# Initialise once — Pinecone + LLM chain are expensive to rebuild per call.
_vector_db = load_vector_db()
_rag_chain, _retriever, _answer_chain = build_rag_chain(_vector_db)


def _clean(text: str) -> str:
    text = re.sub(r"\*+", "", text)
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"\s*\n+\s*", " ", text)
    return text.strip()


def make_target(rag_mode: str):
    """
    Factory: returns a LangSmith-compatible target function for the given RAG mode.
    @traceable(name=...) ensures the trace in LangSmith shows the RAG mode rather
    than the generic function name — __name__ alone is not picked up by the tracer.
    """
    model_name = _agent_model_name()
    input_price, output_price = _PRICING.get(model_name, (0.0, 0.0))

    @traceable(
        name=f"concierge [{rag_mode}]",
        tags=[rag_mode, "concierge", "eval"],
        metadata={"rag_mode": rag_mode, "agent_model": model_name},
    )
    def _target(inputs: dict) -> dict:
        question = inputs["question"]
        try:
            # Retrieve Pinecone context before running the crew so it is available
            # to the faithfulness evaluator. For policy questions this holds the
            # actual source chunks; for product/order questions it may be sparse
            # but the faithfulness evaluator falls back to the reference answer.
            try:
                context_docs = _retriever.invoke(question)
                context = "\n\n".join(d.page_content for d in context_docs)
            except Exception:
                context = ""

            crew = build_crew(
                message=question,
                rag_mode=rag_mode,
                rag_chain=_rag_chain,
                retriever=_retriever,
                answer_chain=_answer_chain,
                vector_db=_vector_db,
            )
            result = crew.kickoff()

            # Attach CrewAI token usage to the LangSmith trace so cost shows up.
            # CrewAI/LiteLLM bypasses LangChain callbacks — without this, the
            # trace has no token counts and LangSmith always displays $0.
            usage = crew.usage_metrics
            if usage and (usage.prompt_tokens or usage.completion_tokens):
                run = get_current_run_tree()
                if run:
                    prompt_tokens = usage.prompt_tokens
                    completion_tokens = usage.completion_tokens
                    run.metadata["usage_metadata"] = {
                        "input_tokens":   prompt_tokens,
                        "output_tokens":  completion_tokens,
                        "total_tokens":   usage.total_tokens,
                        "input_cost":     prompt_tokens * input_price / 1_000_000,
                        "output_cost":    completion_tokens * output_price / 1_000_000,
                    }

            return {"answer": _clean(str(result)), "context": context}
        except Exception as exc:
            print(f"  WARNING: agent failed for '{question[:60]}…' (mode={rag_mode}): {exc}")
            return {"answer": ""}
    return _target


# Default single-mode target — used by the golden dataset generator.
# Set EVAL_RAG_MODE in .env to control which strategy is used.
EVAL_RAG_MODE = os.getenv("EVAL_RAG_MODE", "hyde")
concierge_target = make_target(EVAL_RAG_MODE)
