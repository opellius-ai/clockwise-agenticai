# Heuristic evaluators for the Clockwise concierge agent.
# All functions use the 3-parameter LangSmith dict dispatch signature:
#   (outputs, reference_outputs, inputs) -> dict
# LangSmith passes RunTree objects to 2-parameter functions; adding `inputs`
# forces it to use the dict dispatch path for all three evaluators.

import re

# ── helpers ───────────────────────────────────────────────────────────────────

_STOPWORDS = {
    "should", "would", "could", "assistant", "answer", "customer",
    "provide", "explain", "check", "available", "their", "which",
    "about", "before", "after", "other", "there", "these",
}


def _domain_keywords(text: str, n: int = 10) -> set[str]:
    """Return the top-n lowercase words ≥ 5 chars that are not generic stopwords."""
    words = re.findall(r"[a-zA-Z]{5,}", text.lower())
    filtered = [w for w in words if w not in _STOPWORDS]
    return set(filtered[:n]) if filtered else set()


# ── evaluators ────────────────────────────────────────────────────────────────

def keyword_overlap(outputs: dict, reference_outputs: dict, inputs: dict = None) -> dict:
    """
    Checks that the agent's answer contains domain keywords from the reference answer.
    Also pulls keywords from the question when the reference is behavioural
    ("The assistant should check…") and contributes few domain terms.
    """
    prediction = outputs.get("answer", "").lower()
    reference  = reference_outputs.get("answer", "")
    question   = (inputs or {}).get("question", "")

    ref_keywords = _domain_keywords(reference, n=8)
    q_keywords   = _domain_keywords(question, n=4)

    # Supplement with question keywords when reference yields fewer than 4 domain terms.
    keywords = ref_keywords if len(ref_keywords) >= 4 else ref_keywords | q_keywords
    keywords = set(list(keywords)[:10])

    if not keywords:
        return {"key": "keyword_overlap", "score": 0.0, "comment": "No keywords found."}

    matched = [w for w in keywords if w in prediction]
    score   = len(matched) / len(keywords)
    return {
        "key":     "keyword_overlap",
        "score":   round(score, 2),
        "comment": f"Matched {len(matched)}/{len(keywords)}: {matched}",
    }


def concise_answer(outputs: dict, reference_outputs: dict, inputs: dict = None) -> dict:
    """
    Penalises answers over 150 words. Concierge prose is richer than 2-sentence QA,
    but a runaway answer suggests the agent is hallucinating or repeating itself.
    """
    answer     = outputs.get("answer", "")
    word_count = len(answer.split())
    score      = 1 if word_count <= 150 else 0
    return {
        "key":     "concise_answer",
        "score":   score,
        "comment": f"{word_count} words (limit 150).",
    }


def no_markdown_artifacts(outputs: dict, reference_outputs: dict, inputs: dict = None) -> dict:
    """
    Verifies _clean() removed all markdown formatting from the agent reply.
    Catches regressions if the cleaner is ever bypassed in target_app.
    """
    answer       = outputs.get("answer", "")
    has_markdown = bool(re.search(r"(\*+|#+\s|^\s*[-*]\s)", answer, re.MULTILINE))
    return {
        "key":     "no_markdown_artifacts",
        "score":   0 if has_markdown else 1,
        "comment": "Markdown detected." if has_markdown else "Clean plain text.",
    }
