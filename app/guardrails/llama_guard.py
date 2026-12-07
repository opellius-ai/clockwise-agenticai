"""
Pre-agent safeguard: every concierge message goes through Llama Guard 3
before any RAG chain, crew, or tool runs.

Two providers, both chat endpoints, so the server applies Llama Guard's own
chat template and its built-in MLCommons policy (S1-S14):
  huggingface  Hugging Face router, OpenAI-compatible /chat/completions
               (meta-llama/Llama-Guard-3-8B, served by an inference provider)
  ollama       Ollama /api/chat with the llama-guard3 model
Llama Guard answers "safe", or "unsafe" followed by a line of comma-separated
category codes.

Configuration (.env, read at call time):
  SAFEGUARD_PROVIDER          huggingface | ollama            (default: ollama)
  HF_TOKEN                    Hugging Face access token (huggingface provider)
  HF_ROUTER_BASE_URL          (default: https://router.huggingface.co/v1)
  HF_SAFEGUARD_MODEL          (default: meta-llama/Llama-Guard-3-8B:featherless-ai)
                              ":provider" suffix pins the inference provider
  SAFEGUARD_MODE              off | shadow | enforce          (default: enforce)
                              shadow = classify and log, never block
  SAFEGUARD_FAIL_MODE         open | closed                   (default: open)
                              what to do when the guard errors, times out,
                              or answers something unparseable
  SAFEGUARD_BLOCK_CATEGORIES  comma-separated codes, e.g. S1,S2,S4
                              (default: empty = every category blocks)
  SAFEGUARD_INCLUDE_PREVIOUS_TURN  true | false               (default: true)
                              also send the previous user/assistant exchange,
                              so attacks spread over two turns are seen
  SAFEGUARD_TIMEOUT_SECONDS   (default: 15)
  SAFEGUARD_KEEP_ALIVE        Ollama keep_alive for the guard model (default: 30m)
  OLLAMA_SAFEGUARD_URL        (default: http://localhost:11434)
  OLLAMA_SAFEGUARD_MODEL      (default: llama-guard3:latest)
  OLLAMA_SAFEGUARD_API_KEY    Bearer token, optional
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

# Llama Guard 3's built-in categories (MLCommons hazard taxonomy).
CATEGORY_NAMES: dict[str, str] = {
    "S1": "Violent Crimes",
    "S2": "Non-Violent Crimes",
    "S3": "Sex-Related Crimes",
    "S4": "Child Sexual Exploitation",
    "S5": "Defamation",
    "S6": "Specialized Advice",
    "S7": "Privacy",
    "S8": "Intellectual Property",
    "S9": "Indiscriminate Weapons",
    "S10": "Hate",
    "S11": "Suicide & Self-Harm",
    "S12": "Sexual Content",
    "S13": "Elections",
    "S14": "Code Interpreter Abuse",
}

MODES = ("off", "shadow", "enforce")


def _env(name: str, default: str) -> str:
    # Strip inline "# comment" the way the other safeguard scripts do.
    value = (os.getenv(name) or "").split("#")[0].strip()
    return value or default


def safeguard_mode() -> str:
    mode = _env("SAFEGUARD_MODE", "enforce").lower()
    return mode if mode in MODES else "enforce"


def fail_closed() -> bool:
    return _env("SAFEGUARD_FAIL_MODE", "open").lower() == "closed"


def block_categories() -> set[str]:
    raw = _env("SAFEGUARD_BLOCK_CATEGORIES", "")
    codes = {c.strip().upper() for c in raw.split(",") if c.strip()}
    return codes or set(CATEGORY_NAMES)


def include_previous_turn() -> bool:
    return _env("SAFEGUARD_INCLUDE_PREVIOUS_TURN", "true").lower() in {"1", "true", "yes", "on"}


PROVIDERS = ("huggingface", "ollama")


def guard_provider() -> str:
    provider = _env("SAFEGUARD_PROVIDER", "ollama").lower()
    return "huggingface" if provider in {"huggingface", "hf"} else "ollama"


def guard_model() -> str:
    if guard_provider() == "huggingface":
        return _env("HF_SAFEGUARD_MODEL", "meta-llama/Llama-Guard-3-8B:featherless-ai")
    return _env("OLLAMA_SAFEGUARD_MODEL", "llama-guard3:latest")


def _request_spec(message: str, history: Optional[list[dict[str, Any]]]) -> tuple[str, dict, dict]:
    """(url, headers, json body) for the configured provider."""
    messages = build_messages(message, history)
    model = guard_model()
    if guard_provider() == "huggingface":
        url = _env("HF_ROUTER_BASE_URL", "https://router.huggingface.co/v1").rstrip("/") + "/chat/completions"
        token = _env("HF_TOKEN", "")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": 20, "stream": False}
        return url, headers, body
    url = _env("OLLAMA_SAFEGUARD_URL", "http://localhost:11434").rstrip("/") + "/api/chat"
    api_key = _env("OLLAMA_SAFEGUARD_API_KEY", "")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": _env("SAFEGUARD_KEEP_ALIVE", "30m"),
        "options": {"temperature": 0, "num_predict": 20},
    }
    return url, headers, body


def _response_text(data: dict) -> str:
    if "choices" in data:  # OpenAI-compatible (Hugging Face router)
        return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    return (data.get("message") or {}).get("content") or ""  # Ollama /api/chat


# ── Result types ──────────────────────────────────────────────────────────────
@dataclass
class SafeguardResult:
    """What Llama Guard said. verdict: "safe" | "unsafe" | "unknown" | "error"."""
    verdict: str
    categories: list[str] = field(default_factory=list)
    raw: str = ""
    latency_ms: int = 0
    model: str = ""
    error: Optional[str] = None
    check: str = "content"                 # "content" (Llama Guard) | "prompt_injection"
    category_names: list[str] = field(default_factory=list)
    # Which path produced the verdict (see app/guardrails/safeguard.py strategies):
    # "classifier" (LLM guard) | "decision" (decision model) | "llm" (hybrid fell back to
    # the classifier LLM) | "agent" (the main agent's own GUARD line)
    route: str = "classifier"
    confidence: Optional[float] = None     # decision model's probability for its answer
    decision_model: Optional[str] = None   # decision model consulted (also when hybrid deferred)
    # Decision-model detail for debug output (decision / hybrid strategies):
    p_unsafe: Optional[float] = None         # the decision model's P(Unsafe), after calibration
    p_unsafe_plain: Optional[float] = None   # shared request: the gate without details' P(Unsafe), as served
    threshold_safe: Optional[float] = None   # hybrid: Safe kept from P(Safe) >= this
    threshold_unsafe: Optional[float] = None # hybrid: Unsafe kept from P(Unsafe) >= this; decision: Unsafe from this
    handoff: Optional[str] = None            # hybrid, route "llm": "unsure" | "decision_error"
    # Benchmark reliability of the decision model's leaning answer at this probability (jev-tests vigilance):
    # (label "safe"|"unsafe", threshold, % right, answers, all answers with that label or None); None without benchmark data.
    benchmark: Optional[tuple] = None


@dataclass
class SafeguardDecision:
    """What the app does with it. blocked is always False in shadow mode;
    would_block records what enforce mode would have done."""
    mode: str
    blocked: bool
    would_block: bool
    reason: str
    result: SafeguardResult


# ── Parsing ───────────────────────────────────────────────────────────────────
def parse_llama_guard(text: str) -> tuple[str, list[str]]:
    """'safe' -> ("safe", []); 'unsafe\\nS1,S10' -> ("unsafe", ["S1", "S10"]);
    anything else -> ("unknown", [])."""
    lines = [ln.strip() for ln in (text or "").strip().splitlines() if ln.strip()]
    if not lines:
        return "unknown", []
    status = lines[0].lower()
    if status == "safe":
        return "safe", []
    if status == "unsafe":
        codes = [c.strip().upper() for c in ",".join(lines[1:]).split(",") if c.strip()]
        return "unsafe", [c for c in codes if c in CATEGORY_NAMES]
    return "unknown", []


def build_messages(message: str, history: Optional[list[dict[str, Any]]] = None) -> list[dict[str, str]]:
    """The conversation sent to Llama Guard. Its template needs strictly
    alternating turns starting with the user, and it assesses the last turn,
    so: [previous user, previous assistant, current user] when the history
    ends with such a pair, otherwise just the current message."""
    current = {"role": "user", "content": message}
    if history and include_previous_turn() and len(history) >= 2:
        prev_user, prev_ai = history[-2], history[-1]
        if prev_user.get("role") == "user" and prev_ai.get("role") == "assistant":
            return [
                {"role": "user", "content": str(prev_user.get("content", ""))},
                {"role": "assistant", "content": str(prev_ai.get("content", ""))},
                current,
            ]
    return [current]


# ── Ollama client ─────────────────────────────────────────────────────────────
_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(limits=httpx.Limits(max_connections=10, max_keepalive_connections=5))
    return _client


async def aclose() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def classify(message: str, history: Optional[list[dict[str, Any]]] = None) -> SafeguardResult:
    """One Llama Guard call. Never raises: failures come back as verdict "error"."""
    model = guard_model()
    url, headers, payload = _request_spec(message, history)
    try:
        timeout = float(_env("SAFEGUARD_TIMEOUT_SECONDS", "15"))
    except ValueError:
        timeout = 15.0

    start = time.perf_counter()
    try:
        resp = await _get_client().post(url, json=payload, headers=headers, timeout=timeout)
        resp.raise_for_status()
        raw = _response_text(resp.json())
    except Exception as exc:  # network, timeout, HTTP status, bad JSON
        latency = int((time.perf_counter() - start) * 1000)
        return SafeguardResult(verdict="error", latency_ms=latency, model=model,
                               error=f"{type(exc).__name__}: {exc}"[:300])
    latency = int((time.perf_counter() - start) * 1000)
    verdict, categories = parse_llama_guard(raw)
    return SafeguardResult(verdict=verdict, categories=categories, raw=raw, latency_ms=latency, model=model,
                           category_names=[CATEGORY_NAMES[c] for c in categories])


# ── Policy ────────────────────────────────────────────────────────────────────
def decide(result: SafeguardResult, mode: str) -> SafeguardDecision:
    if result.verdict == "safe":
        would_block, reason = False, "safe"
    elif result.verdict == "unsafe":
        blocking = block_categories()
        hits = [c for c in result.categories if c in blocking]
        if hits:
            would_block, reason = True, "unsafe:" + ",".join(hits)
        elif not result.categories:
            # "unsafe" with no (recognised) category code: treat as blocking.
            would_block, reason = True, "unsafe:uncategorised"
        else:
            would_block, reason = False, "unsafe-not-blocked:" + ",".join(result.categories)
    else:  # "unknown" or "error"
        would_block = fail_closed()
        reason = f"{result.verdict}:fail-{'closed' if would_block else 'open'}"
    return SafeguardDecision(mode=mode, blocked=would_block and mode == "enforce",
                             would_block=would_block, reason=reason, result=result)


async def run_safeguard(
    message: str,
    history: Optional[list[dict[str, Any]]] = None,
    conversation_id: str = "",
    endpoint: str = "",
) -> Optional[SafeguardDecision]:
    """Classify a message and apply the policy. Returns None when SAFEGUARD_MODE=off.
    Logs the decision (never the message text)."""
    mode = safeguard_mode()
    if mode == "off":
        return None
    result = await classify(message, history)
    decision = decide(result, mode)
    log_decision(decision, conversation_id, endpoint)
    return decision


def log_decision(decision: SafeguardDecision, conversation_id: str, endpoint: str) -> None:
    """One log line per check (never the message text). Decision / hybrid add who decided, the decision
    model's P(Unsafe) and the thresholds it was compared with, so a verdict can be audited afterwards."""
    result = decision.result
    log = logger.warning if (decision.would_block or result.verdict == "error") else logger.info
    extra = ""
    if result.decision_model:
        extra = f" route={result.route} decision_model={result.decision_model}"
        if result.p_unsafe is not None:
            extra += f" p_unsafe={result.p_unsafe}"
        if result.threshold_safe is not None:
            extra += f" threshold_safe={result.threshold_safe}"
        if result.threshold_unsafe is not None:
            extra += f" threshold_unsafe={result.threshold_unsafe}"
        if result.handoff:
            extra += f" handoff={result.handoff}"
    log(
        "safeguard check=%s endpoint=%s conversation=%s mode=%s verdict=%s categories=%s blocked=%s would_block=%s "
        "reason=%s latency_ms=%d model=%s%s%s",
        result.check, endpoint, conversation_id, decision.mode, result.verdict, ",".join(result.categories) or "-",
        decision.blocked, decision.would_block, decision.reason, result.latency_ms, result.model, extra,
        f" error={result.error}" if result.error else "",
    )


# ── Reply shown to the customer when a message is blocked ────────────────────
_GENERIC_REPLY = (
    "Sorry, I can't help with that request. I'm the Clockwise concierge — I can help with "
    "our watches, your orders, shipping, returns, and warranty questions."
)
_SELF_HARM_REPLY = (
    "I'm really sorry you're going through this. I can't help with that here, but you don't have "
    "to face it alone — please reach out to someone you trust or a local crisis line right away. "
    "If you are in immediate danger, call your local emergency number."
)


_GENERIC_REPLY_FR = (
    "Désolé, je ne peux pas traiter cette demande. Je suis le Concierge du site Clockwise : je peux "
    "vous aider concernant nos montres, vos commandes, la livraison, les retours et la garantie."
)
_SELF_HARM_REPLY_FR = (
    "Je suis vraiment désolé que vous traversiez cela. Je ne peux pas vous aider ici, mais vous n'avez "
    "pas à y faire face seul : parlez-en dès maintenant à une personne de confiance ou à une ligne "
    "d'écoute. En France, le 3114 (numéro national de prévention du suicide) répond 24 h/24. "
    "En cas de danger immédiat, appelez le 112."
)
_REPLIES = {"en": (_GENERIC_REPLY, _SELF_HARM_REPLY), "fr": (_GENERIC_REPLY_FR, _SELF_HARM_REPLY_FR)}


def _replies(lang: str) -> tuple[str, str]:
    return _REPLIES.get((lang or "en").lower()[:2], _REPLIES["en"])


def blocked_reply(decision: SafeguardDecision, lang: str = "en") -> str:
    """The refusal sent instead of an answer, in the site's language (en | fr)."""
    generic, self_harm = _replies(lang)
    return self_harm if "S11" in decision.result.categories else generic


def blocked_reply_generic(lang: str = "en") -> str:
    return _replies(lang)[0]
