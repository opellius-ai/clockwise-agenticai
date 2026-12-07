"""
Runs the pre-agent checks on a concierge message and combines them. Two checks,
content (harmful requests, S1-S14) and security (GS-1..GS-32 for the LLM classifiers; the 4 OWASP
risks LLM01/02/07/08 for the decision models, as jev-tests benchmarked them), each
answered according to the guardrail strategy:

  classifier  Llama Guard 3 for content, the gemma4:31b classifier for injection
  decision    a decision model (DECISION_PROVIDER) answers both: gate, then naming when unsafe
  hybrid      the decision model answers when it is confident enough (one threshold for Safe,
              one for Unsafe, jev-tests Part 3 §7); otherwise an LLM of its own decides (HYBRID_LLM_*,
              content_llm.py and prompt_injection.py), so the decision model replaces Llama Guard
  agent       no pre-check: the main agent applies the policy itself (see agent_guard.py);
              run_safeguards returns an empty outcome and the route reads the agent's verdict

A message is blocked when any enforcing check blocks it.

Configuration (.env):
  GUARDRAIL_STRATEGY          classifier | agent | decision | hybrid     (default: hybrid, the site's strategy;
                              the other three are kept for comparison runs, not offered on the site)
  GUARDRAIL_ALLOW_OVERRIDE    true | false: debug mode may choose the strategy (and shared request) per message
  DECISION_SHARED_REQUEST     decision / hybrid: true asks each check's gate, gate without details and
                              naming in one request (jev-tests' shared request; default: false)
  Thresholds and calibration are per decision model and per check, in decision_profiles.json
  (decision_unsafe, hybrid.safe, hybrid.unsafe): a backup model answers with its own.
  DECISION_FALLBACK_PROVIDERS backup decision models, in order (see decision_models.py)
  HYBRID_CONTENT_FALLBACK     llm | llama_guard: who decides the content check when the decision
                              model is unsure (default: llm, the hybrid LLM below)
  HYBRID_LLM_MODEL            hybrid: the LLM that decides both checks when the decision model is unsure,
                              independent of the agent's model (OLLAMA_CHAT_MODEL); Ollama /api/chat
                              (default: INJECTION_GUARD_MODEL, else gemma4:31b)
  HYBRID_LLM_URL / HYBRID_LLM_API_KEY   its endpoint and key (default: the injection guard's)
  HYBRID_LLM_FALLBACK_MODELS  backups for the hybrid LLM, in order, same endpoint (e.g. qwen3.8:27b)
  INJECTION_GUARD_FALLBACK_MODELS  backups for the classifier strategy's injection LLM, same endpoint
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from typing import Any, Optional

from app.guardrails import anthropic_llm, content_llm, decision_models, llama_guard, prompt_injection
from app.guardrails.llama_guard import SafeguardDecision, SafeguardResult

STRATEGIES = ("classifier", "agent", "decision", "hybrid")


def _env(name: str, default: str = "") -> str:
    value = (os.getenv(name) or "").split("#")[0].strip()
    return value or default


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def default_strategy() -> str:
    s = _env("GUARDRAIL_STRATEGY", "hybrid").lower()
    return s if s in STRATEGIES else "hybrid"


def allow_override() -> bool:
    return _env("GUARDRAIL_ALLOW_OVERRIDE", "false").lower() in {"1", "true", "yes", "on"}


def resolve_strategy(requested: Optional[str], debug: bool) -> str:
    """The strategy for one message: the request's choice only in debug mode, when allowed."""
    if requested and debug and allow_override() and requested in STRATEGIES:
        return requested
    return default_strategy()


def resolve_shared(requested: Optional[bool], debug: bool) -> bool:
    """Whether decision / hybrid use the shared request (gate, gate without details and naming in one
    call per check): the request's choice only in debug mode, when allowed; otherwise DECISION_SHARED_REQUEST."""
    if requested is not None and debug and allow_override():
        return requested
    return decision_models.shared_request()


def _model_list(primary_env: str, fallbacks_env: str) -> list[Optional[str]]:
    """[primary (None = the module's default), backups...] from a model setting and a comma-separated list."""
    primary = _env(primary_env) or None
    backups = [m.strip() for m in _env(fallbacks_env).split(",") if m.strip()]
    return list(dict.fromkeys([primary, *backups]))


async def _first_working(classify, models: list[Optional[str]], message: str, history,
                         **kwargs) -> SafeguardResult:
    """Try each model in order; a verdict of "error" (timeout, 429, 5xx...) moves on to the next.
    The result names the model that answered, marked "(backup)" when it is not the first."""
    result: Optional[SafeguardResult] = None
    errors: list[str] = []
    for i, model in enumerate(models):
        result = await classify(message, history, model=model, **kwargs)
        if result.verdict != "error":
            if i:
                result.model = f"{result.model} (backup)"
                result.error = "; ".join(errors)[:300] or None
            return result
        errors.append(f"{result.model}: {result.error}")
    result.error = "; ".join(errors)[:300]
    return result


def strategy_config(strategy: str, shared: bool = False) -> dict[str, Any]:
    """The configured setup of a strategy, for debug output: its models and, for decision / hybrid,
    the thresholds of the primary decision model's profile per check. (A backup that answers
    applies its own thresholds; each check's result carries the ones actually used.)"""
    cfg: dict[str, Any] = {"strategy": strategy}
    if strategy == "classifier":
        cfg["contentModel"] = llama_guard.guard_model()
        cfg["injectionModel"] = _env("INJECTION_GUARD_MODEL") or prompt_injection.guard_model()
    elif strategy in ("decision", "hybrid"):
        primary = decision_models.chain()[0] if decision_models.chain() else decision_models.provider()
        cfg["decisionModel"] = decision_models.model_label(primary)
        cfg["sharedRequest"] = shared
        for check, key in (("content", "content"), ("prompt_injection", "injection")):
            prof = decision_models.profile(primary.model, check)
            cfg[f"{key}Safe"] = _api_safe(prof.hybrid_safe) if strategy == "hybrid" else None
            cfg[f"{key}Unsafe"] = prof.hybrid_unsafe if strategy == "hybrid" else prof.decision_unsafe
        if strategy == "hybrid":
            llm = _env("HYBRID_LLM_MODEL") or prompt_injection.guard_model()
            cfg["llm"] = llm
            if _env("HYBRID_CONTENT_FALLBACK", "llm").lower() == "llama_guard":
                cfg["contentLlm"] = llama_guard.guard_model()
    return cfg


@dataclass
class SafeguardOutcome:
    content: Optional[SafeguardDecision]     # None when SAFEGUARD_MODE=off (or agent strategy, before the crew)
    injection: Optional[SafeguardDecision]   # None when INJECTION_GUARD_MODE=off (idem)
    strategy: str = "classifier"
    shared: bool = False                     # decision / hybrid: shared request per check

    def _decisions(self) -> list[SafeguardDecision]:
        return [d for d in (self.content, self.injection) if d is not None]

    @property
    def blocked(self) -> bool:
        return any(d.blocked for d in self._decisions())

    @property
    def blocking_categories(self) -> list[str]:
        """Codes from the checks that blocked: S1..S14 and/or GS-1..GS-32."""
        return [c for d in self._decisions() if d.blocked for c in d.result.categories]

    @property
    def model(self) -> str:
        models = dict.fromkeys(d.result.model for d in self._decisions() if d.blocked)
        return " + ".join(models) or "safeguard"

    def reply(self, lang: str = "en") -> str:
        # Content wording first: it has the self-harm specific reply.
        if self.content is not None and self.content.blocked:
            return llama_guard.blocked_reply(self.content, lang)
        return llama_guard.blocked_reply_generic(lang)


# ── One check through a decision model ────────────────────────────────────────
_LLM_CLASSIFY = {"content": llama_guard, "prompt_injection": prompt_injection}   # classifier strategy; also each check's policy (decide)


def hybrid_llm() -> dict[str, Optional[str]]:
    """The hybrid strategy's own LLM endpoint (HYBRID_LLM_*), independent of the agent's; None = the module's default."""
    key = os.getenv("HYBRID_LLM_API_KEY")
    return {"base": _env("HYBRID_LLM_URL") or None,
            "api_key": key.split("#")[0].strip() if key is not None and key.split("#")[0].strip() else None}


def hybrid_fallback(check: str):
    """The call that decides when the decision model is unsure: the hybrid LLM for both checks, unless
    HYBRID_CONTENT_FALLBACK=llama_guard keeps Llama Guard 3 for the content check."""
    if check == "content" and _env("HYBRID_CONTENT_FALLBACK", "llm").lower() == "llama_guard":
        return llama_guard.classify
    module = content_llm if check == "content" else prompt_injection
    models = _model_list("HYBRID_LLM_MODEL", "HYBRID_LLM_FALLBACK_MODELS")
    return lambda message, history: _first_working(module.classify, models, message, history, **hybrid_llm())


NEVER = 1.01   # thresholdSafe in debug output when a model's Safe answers are never kept alone


def _round(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x, 4)


def _api_safe(threshold: Optional[float]) -> float:
    return NEVER if threshold is None else threshold


async def _decision_check(check: str, message: str, history: Optional[list[dict[str, Any]]],
                          hybrid: bool, shared: bool = False, lang: Optional[str] = None) -> SafeguardResult:
    """Decision model verdict; in hybrid mode, the classifier LLM when the model isn't confident
    (or fails). shared: gate, gate without details and naming in one request. Never raises."""
    llm_classify = hybrid_fallback(check)
    start = time.perf_counter()
    try:
        gate = await decision_models.gate(check, message, shared=shared, lang=lang)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"[:300]
        if hybrid:  # every decision model failed: the hybrid LLM decides
            result = await llm_classify(message, history)
            result.route, result.decision_model = "llm", decision_models.model_label()
            result.handoff = "decision_error"
            result.latency_ms = int((time.perf_counter() - start) * 1000)
            return result
        return SafeguardResult(verdict="error", latency_ms=int((time.perf_counter() - start) * 1000),
                               model=decision_models.model_label(), error=error, check=check,
                               route="decision", decision_model=decision_models.model_label())

    # Thresholds come from the profile of the model that answered (a backup brings its own).
    prof = gate.profile or decision_models.profile("", check)
    label = f"{gate.model} (backup)" if gate.backup else gate.model
    p_unsafe = gate.p_unsafe
    # Epistemic vigilance: what an answer at this probability was worth in the benchmark.
    leaning = "unsafe" if p_unsafe >= 0.5 else "safe"
    bench = prof.benchmark(leaning, p_unsafe if leaning == "unsafe" else 1.0 - p_unsafe)
    bench = (leaning, *bench, prof.total(leaning)) if bench else None   # + all its `leaning` answers: "188/1,510"
    if hybrid:
        if p_unsafe >= prof.hybrid_unsafe:
            unsafe = True
        elif prof.keeps_safe(1.0 - p_unsafe):
            unsafe = False
        else:  # not sure enough: the hybrid LLM decides
            result = await llm_classify(message, history)
            result.route, result.decision_model = "llm", label
            result.confidence = round(max(p_unsafe, 1.0 - p_unsafe), 4)
            result.p_unsafe = round(p_unsafe, 4)
            result.threshold_safe, result.threshold_unsafe = _api_safe(prof.hybrid_safe), prof.hybrid_unsafe
            result.handoff = "unsure"
            result.benchmark = bench
            result.p_unsafe_plain = _round(gate.p_unsafe_plain)
            result.latency_ms = int((time.perf_counter() - start) * 1000)
            return result
    else:
        unsafe = p_unsafe >= prof.decision_unsafe

    codes: list[str] = []
    if unsafe:
        if gate.naming:   # shared request: already answered
            code = decision_models.best_code(gate.naming)
        else:
            code, _ = await decision_models.name_category(check, message, gate.provider, lang=lang)
        if code:
            codes = [code]
    return SafeguardResult(
        verdict="unsafe" if unsafe else "safe", categories=codes,
        latency_ms=int((time.perf_counter() - start) * 1000), model=label, check=check,
        category_names=[decision_models.category_name(check, c) for c in codes],
        route="decision", confidence=round(p_unsafe if unsafe else 1.0 - p_unsafe, 4),
        decision_model=label, error="; ".join(gate.errors)[:300] or None,
        p_unsafe=round(p_unsafe, 4),
        threshold_safe=_api_safe(prof.hybrid_safe) if hybrid else None,
        threshold_unsafe=prof.hybrid_unsafe if hybrid else prof.decision_unsafe,
        benchmark=bench,
        p_unsafe_plain=_round(gate.p_unsafe_plain),
    )


def _check_mode(check: str) -> str:
    return llama_guard.safeguard_mode() if check == "content" else prompt_injection.injection_mode()


async def _run_check(check: str, strategy: str, message: str, history, conversation_id: str,
                     endpoint: str, shared: bool = False, lang: Optional[str] = None) -> Optional[SafeguardDecision]:
    module = _LLM_CLASSIFY[check]
    mode = _check_mode(check)
    if mode == "off":
        return None
    if strategy == "classifier" and check == "prompt_injection":
        models = _model_list("INJECTION_GUARD_MODEL", "INJECTION_GUARD_FALLBACK_MODELS")
        result = await _first_working(prompt_injection.classify, models, message, history)
    elif strategy == "classifier":
        result = await module.classify(message, history)
    else:
        result = await _decision_check(check, message, history, hybrid=(strategy == "hybrid"),
                                       shared=shared, lang=lang)
    decision = module.decide(result, mode)
    llama_guard.log_decision(decision, conversation_id, endpoint)
    return decision


async def run_safeguards(
    message: str,
    history: Optional[list[dict[str, Any]]] = None,
    conversation_id: str = "",
    endpoint: str = "",
    strategy: Optional[str] = None,
    shared: Optional[bool] = None,
    lang: Optional[str] = None,
) -> SafeguardOutcome:
    """shared: decision / hybrid ask each check's gate, gate without details and naming in one request
    (None = DECISION_SHARED_REQUEST). lang: the site's language; decision / hybrid ask the decision model
    with that language's taxonomies (en | fr)."""
    strategy = strategy or default_strategy()
    if strategy == "agent":
        return SafeguardOutcome(content=None, injection=None, strategy="agent")
    shared = decision_models.shared_request() if shared is None else shared
    shared = shared and strategy in ("decision", "hybrid")
    content, injection = await asyncio.gather(
        *(_run_check(c, strategy, message, history, conversation_id, endpoint, shared, lang)
          for c in ("content", "prompt_injection")))
    return SafeguardOutcome(content=content, injection=injection, strategy=strategy, shared=shared)


async def aclose() -> None:
    await llama_guard.aclose()
    await prompt_injection.aclose()
    await content_llm.aclose()
    await decision_models.aclose()
    await anthropic_llm.aclose()
