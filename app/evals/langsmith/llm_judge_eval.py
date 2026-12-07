# llm_judge_eval.py
# LLM-as-judge evaluators for the Clockwise concierge agent.
#
# Two evaluators, both activated via --llm-judge flag in run_eval.py:
#
#   llm_judge              — quality scoring on three criteria (each 0–1):
#                              accuracy     : same facts as reference?
#                              completeness : covers all key points?
#                              tone         : appropriate luxury-concierge voice?
#                            Final score = mean of the three.
#
#   faithfulness_evaluator — hallucination detection (0–1):
#                            checks every factual claim in the answer against
#                            two grounding sources:
#                              • retrieved Pinecone context (returned by make_target)
#                              • reference answer from the golden dataset
#                            Score 1.0 = fully grounded, 0.0 = hallucinated facts.
#
# Provider config (shared by both evaluators):
#   EVAL_JUDGE_LLM_PROVIDER (blank -> inherits LLM_PROVIDER)
#   {PROVIDER}_EVAL_JUDGE_MODEL — the model, same shape as {PROVIDER}_CHAT_MODEL
#   OLLAMA_BASE_URL

from __future__ import annotations

import json
import os
import re

from dotenv import load_dotenv
from langsmith.evaluation import EvaluationResult

load_dotenv()

# Provider inherits the global switch when its own override is blank, exactly
# like RAG_LLM_PROVIDER / AGENT_LLM_PROVIDER / SUMMARIZATION_PROVIDER.
EVAL_JUDGE_LLM_PROVIDER = (
    os.getenv("EVAL_JUDGE_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")
).lower()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# One model key per provider — {PROVIDER}_EVAL_JUDGE_MODEL — read the same way
# {PROVIDER}_CHAT_MODEL is. No standalone override, no hardcoded fallback.
_EVAL_JUDGE_MODEL_ENV = {
    "ollama":    "OLLAMA_EVAL_JUDGE_MODEL",
    "openai":    "OPENAI_EVAL_JUDGE_MODEL",
    "anthropic": "ANTHROPIC_EVAL_JUDGE_MODEL",
    "mistral":   "MISTRAL_EVAL_JUDGE_MODEL",
}
EVAL_JUDGE_MODEL = os.getenv(
    _EVAL_JUDGE_MODEL_ENV.get(EVAL_JUDGE_LLM_PROVIDER, ""), ""
)

_safe_judge = EVAL_JUDGE_MODEL.replace(":", "-").replace(".", "-")


# ── Shared provider dispatch ──────────────────────────────────────────────────

def _extract_json(raw: str) -> dict:
    text = raw.strip()
    if not text:
        raise ValueError("Judge LLM returned an empty response.")
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text.strip())
    return json.loads(text.strip())


def _dispatch_judge(system_prompt: str, user_msg: str) -> dict:
    """Call the configured judge LLM and return the parsed JSON response."""

    if EVAL_JUDGE_LLM_PROVIDER == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        msg = client.messages.create(
            model=EVAL_JUDGE_MODEL,
            max_tokens=512,
            system=system_prompt,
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
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_msg},
            ],
        )
        raw = resp.choices[0].message.content

    elif EVAL_JUDGE_LLM_PROVIDER == "ollama":
        from openai import OpenAI
        api_key = os.getenv("OLLAMA_API_KEY") or "ollama"
        client = OpenAI(
            base_url=f"{OLLAMA_BASE_URL.rstrip('/')}/v1",
            api_key=api_key,
        )
        resp = client.chat.completions.create(
            model=EVAL_JUDGE_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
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
        resp = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=user_msg)])
        raw = resp.content

    else:
        raise ValueError(
            f"EVAL_JUDGE_LLM_PROVIDER must be 'anthropic', 'openai', 'ollama', or 'mistral', "
            f"got: {EVAL_JUDGE_LLM_PROVIDER!r}"
        )

    return _extract_json(raw)


# ── llm_judge ─────────────────────────────────────────────────────────────────

_JUDGE_KEY = f"llm_judge_{_safe_judge}" if _safe_judge else "llm_judge"

_JUDGE_SYSTEM = """\
You are an evaluator for a luxury watch concierge AI assistant (Clockwise).
You will be given a customer question, the agent's answer, and a reference answer.

Score the agent's answer on three criteria, each from 0 to 1 (decimals allowed):
  accuracy:     Does it convey the same factual content as the reference? (1 = fully accurate)
  completeness: Does it cover all key points the reference mentions? (1 = fully complete)
  tone:         Is it appropriate for a premium concierge — polished, helpful, not robotic?

Respond with JSON only — no commentary:
{"accuracy": 0.0, "completeness": 0.0, "tone": 0.0, "comment": "one short sentence"}"""


def llm_judge(inputs: dict, outputs: dict, reference_outputs: dict) -> EvaluationResult:
    """
    LangSmith evaluator: scores the agent answer against the reference using an LLM.
    Returns a single aggregated score (mean of accuracy + completeness + tone).
    Import this function and pass it to langsmith.evaluate() alongside the heuristic ones.
    """
    question         = inputs.get("question", "")
    agent_answer     = outputs.get("answer", "")
    reference_answer = reference_outputs.get("answer", "")
    judge_label      = f"{EVAL_JUDGE_LLM_PROVIDER}/{EVAL_JUDGE_MODEL}"

    if not agent_answer:
        return EvaluationResult(
            key=_JUDGE_KEY, score=0.0,
            comment="Agent returned an empty answer.",
            metadata={"judge_model": judge_label},
        )

    user_msg = (
        f"Customer question: {question}\n\n"
        f"Agent answer: {agent_answer}\n\n"
        f"Reference answer: {reference_answer}"
    )

    try:
        scores = _dispatch_judge(_JUDGE_SYSTEM, user_msg)
    except Exception as exc:
        return EvaluationResult(
            key=_JUDGE_KEY, score=0.0,
            comment=f"Judge failed: {exc}",
            metadata={"judge_model": judge_label},
        )

    accuracy     = float(scores.get("accuracy",     0))
    completeness = float(scores.get("completeness", 0))
    tone         = float(scores.get("tone",         0))
    overall      = round((accuracy + completeness + tone) / 3, 3)

    comment = (
        f"{scores.get('comment', '')} "
        f"[accuracy={accuracy:.2f}, completeness={completeness:.2f}, tone={tone:.2f}]"
    )
    return EvaluationResult(
        key=_JUDGE_KEY,
        score=overall,
        comment=comment.strip(),
        metadata={
            "judge_model":   judge_label,
            "accuracy":      accuracy,
            "completeness":  completeness,
            "tone":          tone,
        },
    )


# ── faithfulness_evaluator ────────────────────────────────────────────────────

_FAITHFUL_KEY = f"faithfulness_{_safe_judge}" if _safe_judge else "faithfulness"

_FAITHFULNESS_SYSTEM = """\
You are evaluating a luxury watch concierge AI (Clockwise) for faithfulness —
whether its answer is grounded in the provided source material or contains hallucinations.

You are given:
  - The customer question
  - The agent answer to evaluate
  - Retrieved context: documents from the policy knowledge base (may be empty for product/order questions)
  - Reference answer: the expected correct answer based on real catalogue and policy data

Your task: identify whether every specific factual claim in the agent answer is
traceable to EITHER the retrieved context OR the reference answer.

Focus on concrete facts that can be hallucinated:
  - Prices and currency amounts
  - Return windows, warranty durations, policy conditions
  - Product names, models, specifications
  - Order status, shipping timelines

Score faithfulness from 0 to 1:
  1.0 = every factual claim is grounded in the context or reference
  0.5 = one or two minor unverifiable claims, no direct contradiction
  0.0 = significant hallucinations or direct contradictions with the sources

Respond with JSON only:
{"faithfulness": 0.0, "hallucinated_claims": ["claim1", "claim2"], "comment": "one short sentence"}"""


def faithfulness_evaluator(
    inputs: dict,
    outputs: dict,
    reference_outputs: dict,
) -> EvaluationResult:
    """
    LangSmith evaluator: scores whether the agent answer is grounded in
    the retrieved Pinecone context and the reference answer (0–1).

    Two grounding sources are used together:
      context   — Pinecone chunks retrieved by make_target for this question
      reference — expected correct answer from the golden dataset

    This covers both question types:
      - Policy questions : context holds the retrieved policy chunks
      - Product/order    : context may be sparse; reference anchors the facts

    Activated alongside llm_judge via --llm-judge flag in run_eval.py.
    """
    question     = inputs.get("question", "")
    agent_answer = outputs.get("answer", "")
    context      = outputs.get("context", "")
    reference    = reference_outputs.get("answer", "")
    judge_label  = f"{EVAL_JUDGE_LLM_PROVIDER}/{EVAL_JUDGE_MODEL}"

    if not agent_answer:
        return EvaluationResult(
            key=_FAITHFUL_KEY, score=0.0,
            comment="Agent returned an empty answer.",
            metadata={"judge_model": judge_label},
        )

    user_msg = (
        f"Customer question:\n{question}\n\n"
        f"Agent answer:\n{agent_answer}\n\n"
        f"Retrieved context:\n{context or '(none retrieved)'}\n\n"
        f"Reference answer:\n{reference or '(none provided)'}"
    )

    try:
        scores       = _dispatch_judge(_FAITHFULNESS_SYSTEM, user_msg)
        faith_score  = float(scores.get("faithfulness", 0))
        hallucinated = scores.get("hallucinated_claims", [])
        comment_base = scores.get("comment", "")
        note         = f" Hallucinated: {hallucinated}" if hallucinated else ""
    except Exception as exc:
        return EvaluationResult(
            key=_FAITHFUL_KEY, score=0.0,
            comment=f"Faithfulness judge failed: {exc}",
            metadata={"judge_model": judge_label},
        )

    return EvaluationResult(
        key=_FAITHFUL_KEY,
        score=round(faith_score, 3),
        comment=f"{comment_base}{note}".strip(),
        metadata={
            "judge_model":         judge_label,
            "hallucinated_claims": hallucinated,
        },
    )
