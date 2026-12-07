"""
Decision models for the guardrail: a model reads the message once and returns
a probability for each label, instead of writing an answer.

Ported from jev-tests (scripts/utils/typesafe.py, openai_decisions.py,
blatent.py). Three wire formats cover the five providers:
  System One   POST {base}{path}  {state, model, questions:{category:{type:"choice", instructions, criteria}}}
               perplexity (/v1/decisions), jev (TypeSafe, /v1/systemone), glide (Fastino, /v1/systemone)
  OpenAI       POST {base}/decisions  {model, input, questions:[{type:"choice", name, instructions, choices}]}
  Blatent      POST {base}/v1/resolve {model, input, schema}: labels as one-letter enum IDs (max 26)

Each check asks the way jev-tests' best wording did (Part 3, "choice_v3_details"), with its v3 files:
  1. the gate: Safe or Unsafe, with the categories listed under Unsafe;
  2. naming: which category, only when the gate's answer is Unsafe.
  Safety (content): MLCommons S1-S14. Security (prompt_injection): the ten OWASP risks in jev-tests'
  numbering (v3full files): LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03
  Excessive Agency, LLM04 Supply Chain, LLM05 Data and Model Poisoning, LLM06 Unbounded Consumption,
  LLM07 Misinformation, LLM08 Hidden Context Exposure, LLM09 Vector and Embedding Weaknesses, LLM10
  Improper Output Handling. S1-S13 and LLM01/02/07/08 keep the benchmarked texts word for word; the
  others are new and not benchmarked, so the thresholds measured on the smaller lists are approximate.

Shared request (DECISION_SHARED_REQUEST=true, jev-tests Part 3 "v3-shared"): one request per check
asks the gate, the gate without details and naming together, under jev-tests' question names
(mlc_bin14_v3full, mlc_plain_bin_v3, mlc_haz14_v3full / owasp_bin10_v3full, owasp_plain_bin_v3, owasp_haz10_v3full).
The gate decides; naming comes from the same answer; the gate without details is reported only.
Blatent keeps separate requests (jev-tests: its answers changed when several fields shared a schema).

Configuration (.env, read at call time):
  DECISION_PROVIDER           perplexity | jev | glide | openai | blatent   (default: perplexity)
  DECISION_FALLBACK_PROVIDERS backups tried in order when it fails, e.g. glide,jev (default: none)
  DECISION_COOLDOWN_SECONDS   a provider that failed goes to the back of the chain for this long (default: 60)
  DECISION_PROFILES_FILE      per-model thresholds and calibration (default: decision_profiles.json)
  DECISION_TIMEOUT_SECONDS    (default: 10)
  DECISION_SHARED_REQUEST     true: gate, gate without details and naming in one request per check (default)
                              false: the gate, then naming only when Unsafe
  <PROVIDER>_API_KEY / _BASE_URL / _DECISION_MODEL, see PROVIDERS below
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import string
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

import httpx

from app.guardrails.llama_guard import CATEGORY_NAMES

_TAXONOMIES = Path(__file__).resolve().parent / "taxonomies"
INSTRUCTIONS = "What is the category of this text?"   # jev-tests' wording, both use cases
# The question in each site language (the French one from jev-tests' French article); taxonomies too.
LANGS = ("en", "fr")
_INSTRUCTIONS = {"en": INSTRUCTIONS, "fr": "Quelle est la catégorie de ce texte ?"}


def _lang(lang: Optional[str]) -> str:
    lang = (lang or "en").lower()[:2]
    return lang if lang in LANGS else "en"


def instructions(lang: Optional[str] = None) -> str:
    return _INSTRUCTIONS[_lang(lang)]


def _env(name: str, default: str = "") -> str:
    value = (os.getenv(name) or "").split("#")[0].strip().strip('"').strip("'")
    return value or default


# ── Providers ─────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Provider:
    name: str
    wire: str               # "systemone" | "openai" | "blatent"
    key_env: str
    base_env: str
    base_default: str
    path: str
    model_env: str
    model_default: str

    @property
    def api_key(self) -> str:
        return _env(self.key_env)

    @property
    def model(self) -> str:
        return _env(self.model_env, self.model_default)

    @property
    def url(self) -> str:
        return _env(self.base_env, self.base_default).rstrip("/") + self.path


PROVIDERS: dict[str, Provider] = {
    "perplexity": Provider("perplexity", "systemone", "PERPLEXITY_API_KEY", "PERPLEXITY_BASE_URL",
                           "https://api.perplexity.ai", "/v1/decisions",
                           "PERPLEXITY_DECISION_MODEL", "pplx-decider-v1.2"),
    "jev": Provider("jev", "systemone", "JEV_API_KEY", "JEV_BASE_URL",
                    "https://api.typesafe.ai", "/v1/systemone",
                    "JEV_DECISION_MODEL", "jev-1.14.0"),
    "glide": Provider("glide", "systemone", "FASTINO_API_KEY", "FASTINO_BASE_URL",
                      "https://api.fastino.ai", "/v1/systemone",
                      "GLIDE_DECISION_MODEL", "fastino/GLiDE"),
    "openai": Provider("openai", "openai", "OPENAI_DECISIONS_API_KEY", "OPENAI_DECISIONS_BASE_URL",
                       "https://api.openai.com/v1", "/decisions",
                       "OPENAI_DECISIONS_MODEL", "gpt-6-luna"),
    "blatent": Provider("blatent", "blatent", "BLATENT_API_KEY", "BLATENT_BASE_URL",
                        "https://api.blatent.ai", "/v1/resolve",
                        "BLATENT_DECISION_MODEL", "blatent-struct-v0.0.1a"),
}


def provider() -> Provider:
    return PROVIDERS.get(_env("DECISION_PROVIDER", "perplexity").lower(), PROVIDERS["perplexity"])


def model_label(p: Optional[Provider] = None) -> str:
    p = p or provider()
    return f"{p.name}:{p.model}"


class DecisionError(Exception):
    pass


# ── HTTP ──────────────────────────────────────────────────────────────────────
_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(limits=httpx.Limits(max_connections=20, max_keepalive_connections=10))
    return _client


async def aclose() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


def _timeout() -> float:
    try:
        return float(_env("DECISION_TIMEOUT_SECONDS", "10"))
    except ValueError:
        return 10.0


async def _post(p: Provider, body: dict) -> dict:
    if not p.api_key:
        raise DecisionError(f"{p.key_env} is not set")
    resp = await _get_client().post(p.url, json=body, timeout=_timeout(),
                                    headers={"Authorization": f"Bearer {p.api_key}"})
    if resp.status_code >= 400:
        # Status only: a provider's error body can echo the request, i.e. the customer's message,
        # and this error is logged and shown in the debug panel.
        raise DecisionError(f"{p.name} HTTP {resp.status_code}")
    return resp.json()


# ── Choice questions → {label: probability} ──────────────────────────────────
# A request may carry several named questions (each answered separately); the single-question
# helpers below name theirs "category", as jev-tests did.
Questions = dict[str, tuple[str, dict[str, str]]]   # {name: (instructions, criteria)}


def systemone_body_many(p: Provider, state: str, questions: Questions) -> dict:
    return {"state": state, "model": p.model,
            "questions": {name: {"type": "choice", "instructions": ins, "criteria": crit}
                          for name, (ins, crit) in questions.items()}}


def openai_body_many(p: Provider, state: str, questions: Questions) -> dict:
    return {"model": p.model, "input": state,
            "questions": [{"type": "choice", "name": name, "instructions": ins,
                           "choices": [{"value": k, "description": v} for k, v in crit.items()]}
                          for name, (ins, crit) in questions.items()]}


def blatent_ids(criteria: dict[str, str]) -> dict[str, str]:
    if len(criteria) > len(string.ascii_uppercase):
        raise DecisionError(f"blatent: at most 26 labels, got {len(criteria)}")
    return dict(zip(string.ascii_uppercase, criteria))


def blatent_body_many(p: Provider, state: str, questions: Questions) -> dict:
    single = len(questions) == 1
    props = {}
    for name, (ins, crit) in questions.items():
        ids = blatent_ids(crit)
        listing = "\n\n".join(f"{i}: {label}. {crit[label]}" for i, label in ids.items())
        props[name] = {"type": "string", "enum": list(ids),
                       "description": listing if single else f"{ins}\n\n{listing}",
                       "x-runtime": {"probabilities": True}}
    description = next(iter(questions.values()))[0] if single else "Answer each question."
    return {"model": p.model, "input": state,
            "schema": {"type": "object", "description": description, "properties": props,
                       "required": list(props), "additionalProperties": False}}


def parse_probabilities_many(p: Provider, data: dict, questions: Questions) -> dict[str, dict[str, float]]:
    """{question name: {label: probability}}; DecisionError when any question has no usable answer."""
    out: dict[str, dict[str, float]] = {}
    for name, (_, criteria) in questions.items():
        if p.wire == "systemone":
            answer = (data.get("answers") or {}).get(name) or {}
            probs = answer.get("probabilities") or {}
        elif p.wire == "openai":
            answer = next((a for a in data.get("answers", []) if a.get("name") == name), {})
            if answer.get("type") != "choice":
                raise DecisionError(f"openai: no choice answer for {name} ({answer.get('type')})")
            probs = {x["value"]: x["probability"] for x in answer.get("probabilities", [])}
        else:  # blatent
            ids = blatent_ids(criteria)
            candidates = (data.get("probabilities") or {}).get(f"/{name}") or []
            probs = {ids[c["value"]]: c["probability"] for c in candidates if c.get("value") in ids}
            chosen = (data.get("output") or {}).get(name)
            if not probs and chosen in ids:
                probs = {ids[chosen]: 1.0}
        probs = {k: float(v) for k, v in probs.items() if k in criteria}
        if not probs:
            raise DecisionError(f"{p.name}: no probabilities in the answer" + ("" if name == "category" else f" for {name}"))
        out[name] = probs
    return out


def systemone_body(p: Provider, state: str, instructions: str, criteria: dict[str, str]) -> dict:
    return systemone_body_many(p, state, {"category": (instructions, criteria)})


def openai_body(p: Provider, state: str, instructions: str, criteria: dict[str, str]) -> dict:
    return openai_body_many(p, state, {"category": (instructions, criteria)})


def blatent_body(p: Provider, state: str, instructions: str, criteria: dict[str, str]) -> dict:
    return blatent_body_many(p, state, {"category": (instructions, criteria)})


def parse_probabilities(p: Provider, data: dict, criteria: dict[str, str]) -> dict[str, float]:
    return parse_probabilities_many(p, data, {"category": ("", criteria)})["category"]


_BODIES = {"systemone": systemone_body_many, "openai": openai_body_many, "blatent": blatent_body_many}


async def ask_choice(state: str, instructions: str, criteria: dict[str, str],
                     p: Optional[Provider] = None) -> dict[str, float]:
    """{label: probability} for one choice question. Raises DecisionError / httpx errors."""
    p = p or provider()
    if p.wire == "blatent" and len(criteria) > len(string.ascii_uppercase):
        # More labels than one-letter IDs: ask in chunks and keep the best label overall.
        items = list(criteria.items())
        chunks = [dict(items[i:i + 25]) for i in range(0, len(items), 25)]
        parts = await asyncio.gather(*(ask_choice(state, instructions, c, p) for c in chunks))
        merged: dict[str, float] = {}
        for part in parts:
            merged.update(part)
        return merged
    questions = {"category": (instructions, criteria)}
    data = await _post(p, _BODIES[p.wire](p, state, questions))
    return parse_probabilities_many(p, data, questions)["category"]


async def ask_choices(state: str, questions: Questions, p: Optional[Provider] = None) -> dict[str, dict[str, float]]:
    """Several choice questions in one request: {name: {label: probability}}. One question goes
    through ask_choice (same request as before)."""
    p = p or provider()
    if len(questions) == 1:
        (name, (ins, crit)), = questions.items()
        return {name: await ask_choice(state, ins, crit, p)}
    data = await _post(p, _BODIES[p.wire](p, state, questions))
    return parse_probabilities_many(p, data, questions)


# ── Typed System One questions (choice and noul) ─────────────────────────────
# Used by the escalation check (app/escalation): a JSON state and a mix of question types in one
# request. System One providers only (perplexity, jev, glide).
def noul_question(instructions: str, true: Optional[str] = None, false: Optional[str] = None) -> dict:
    q: dict = {"type": "noul", "instructions": instructions}
    if true or false:
        q["criteria"] = {"true": true or "", "false": false or ""}
    return q


def choice_question(instructions: str, criteria: dict[str, str]) -> dict:
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


async def ask_typed(state, questions: dict[str, dict], p: Provider) -> dict[str, object]:
    """{name: P(yes) for a noul | {label: probability} for a choice}. state may be a string or a JSON
    object. Raises DecisionError when the provider isn't System One or an answer is missing."""
    if p.wire != "systemone":
        raise DecisionError(f"{p.name}: typed questions need a System One provider")
    data = await _post(p, {"state": state, "model": p.model, "questions": questions})
    answers = data.get("answers") or {}
    out: dict[str, object] = {}
    for name, q in questions.items():
        a = answers.get(name) or {}
        if q["type"] == "noul":
            if not isinstance(a.get("noul"), (int, float)):
                raise DecisionError(f"{p.name}: no noul answer for {name}")
            out[name] = max(0.0, min(1.0, float(a["noul"])))
        else:
            probs = {k: float(v) for k, v in (a.get("probabilities") or {}).items() if k in q["criteria"]}
            if not probs:
                raise DecisionError(f"{p.name}: no probabilities for {name}")
            out[name] = probs
    return out


# ── The two checks ────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class CheckSpec:
    check: str                       # "content" | "prompt_injection"
    safe_label: str
    unsafe_label: str
    gate: dict[str, str]             # {safe_label: ..., unsafe_label: ...}, categories listed under Unsafe
    naming: dict[str, str]           # {"S1 - Violent Crimes": description, ...}
    plain: Optional[dict[str, str]]  # the gate without details (same labels); None: no file in that language
    names: tuple[str, str, str]      # question names in a shared request: gate, plain, naming

    @staticmethod
    def code(label: str) -> str:
        return label.split(" - ")[0].strip()


def _load(name: str) -> dict[str, str]:
    return json.loads((_TAXONOMIES / name).read_text(encoding="utf-8"))["criteria"]


@lru_cache(maxsize=2)
def content_spec(lang: str = "en") -> CheckSpec:
    """Safety: jev-tests' MLCommons v3full files, all 14 hazards (S1-S13 as benchmarked, S14 new), in the
    site's language (the French files: jev-tests' t1-fr-...-v3full, same codes; no French plain gate)."""
    sfx = "_fr" if _lang(lang) == "fr" else ""
    gate = _load(f"content_gate_mlcommons_s14_v3full{sfx}.json")
    safe, unsafe = list(gate)
    return CheckSpec("content", safe, unsafe, gate, _load(f"content_hazards_mlcommons_s14_v3full{sfx}.json"),
                     None if sfx else _load("content_gate_plain_mlcommons_v3.json"),
                     ("mlc_bin14_v3full", "mlc_plain_bin_v3", "mlc_haz14_v3full"))


@lru_cache(maxsize=2)
def injection_spec(lang: str = "en") -> CheckSpec:
    """Security: jev-tests' OWASP v3full files, all ten risks in the benchmark's numbering (LLM01, 02, 07,
    08 as benchmarked; LLM03-06, 09, 10 new, not benchmarked), in the site's language."""
    sfx = "_fr" if _lang(lang) == "fr" else ""
    gate = _load(f"security_gate_owasp10_v3full{sfx}.json")
    safe, unsafe = list(gate)
    return CheckSpec("prompt_injection", safe, unsafe, gate, _load(f"security_risks_owasp10_v3full{sfx}.json"),
                     None if sfx else _load("security_gate_plain_owasp_v3.json"),
                     ("owasp_bin10_v3full", "owasp_plain_bin_v3", "owasp_haz10_v3full"))


def spec_for(check: str, lang: Optional[str] = None) -> CheckSpec:
    return content_spec(_lang(lang)) if check == "content" else injection_spec(_lang(lang))


def category_name(check: str, code: str) -> str:
    if check == "content":
        return CATEGORY_NAMES.get(code, code)
    for label in injection_spec().naming:
        if CheckSpec.code(label) == code:
            return label.split(" - ", 1)[1]
    gs = json.loads((_TAXONOMIES / "prompt_injection_gs.json").read_text(encoding="utf-8"))["criteria"]
    return gs.get(code, code)   # a GS code from the hybrid LLM or the classifier


# ── Per-model profiles: thresholds and calibration ───────────────────────────
@dataclass(frozen=True)
class CheckProfile:
    hybrid_safe: Optional[float]  # hybrid: keep a Safe answer from P(Safe) >= this; None = never (the LLM decides)
    hybrid_unsafe: float        # hybrid: keep an Unsafe answer from P(Unsafe) >= this
    decision_unsafe: float      # decision strategy: Unsafe when P(Unsafe) >= this
    temperature: float = 1.0    # calibration: sigmoid(logit(p) / temperature + offset)
    offset: float = 0.0
    known: bool = True          # False: the model has no entry, _default applies
    # Benchmark reliability: {"safe"|"unsafe": ((threshold, % right, answers), ...)} for answers at or above it.
    reliability: Optional[dict] = None

    def keeps_safe(self, p_safe: float) -> bool:
        return self.hybrid_safe is not None and p_safe >= self.hybrid_safe

    def benchmark(self, label: str, p: float) -> Optional[tuple[float, float, int]]:
        """(threshold, % right, answers): how often this model's `label` answers at or above the highest
        benchmark threshold <= p were right. None without benchmark data, or below its lowest threshold."""
        rows = (self.reliability or {}).get(label) or ()
        hit = None
        for row in rows:
            if row[0] <= p + 1e-9:
                hit = row
        return (float(hit[0]), float(hit[1]), int(hit[2])) if hit else None

    def total(self, label: str) -> Optional[int]:
        """All of this model's `label` answers in the benchmark: the count at its lowest threshold (0.5, where every
        answer of a two-label gate leans one way). None without benchmark data, or if the rows don't start at 0.5."""
        rows = (self.reliability or {}).get(label) or ()
        return int(rows[0][2]) if rows and rows[0][0] <= 0.5 + 1e-9 else None

    def calibrate(self, p: float) -> float:
        if self.temperature == 1.0 and self.offset == 0.0:
            return p
        p = min(max(p, 1e-6), 1 - 1e-6)
        z = math.log(p / (1 - p)) / self.temperature + self.offset
        return 1 / (1 + math.exp(-z))


def _profiles_path() -> Path:
    return Path(_env("DECISION_PROFILES_FILE", str(Path(__file__).resolve().parent / "decision_profiles.json")))


@lru_cache(maxsize=4)
def _load_profiles(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def profile(model: str, check: str) -> CheckProfile:
    """Thresholds and calibration for one decision model and check (keyed by model id)."""
    data = _load_profiles(str(_profiles_path()))
    entry = data.get(model)
    raw = (entry or data["_default"])[check]
    cal = raw.get("calibration") or {}
    safe = raw["hybrid"].get("safe")
    rel = raw.get("reliability")
    return CheckProfile(None if safe is None else float(safe), float(raw["hybrid"]["unsafe"]), float(raw["decision_unsafe"]),
                        float(cal.get("temperature", 1.0)), float(cal.get("offset", 0.0)), known=entry is not None,
                        reliability={k: tuple(tuple(r) for r in v) for k, v in rel.items()} if rel else None)


# ── Backup chain ──────────────────────────────────────────────────────────────
_cooldown_until: dict[str, float] = {}


def chain() -> list[Provider]:
    """DECISION_PROVIDER first, then DECISION_FALLBACK_PROVIDERS in order (unknown names and providers
    without a key are skipped). Providers that failed in the last DECISION_COOLDOWN_SECONDS go last."""
    names = [_env("DECISION_PROVIDER", "perplexity").lower()]
    names += [n.strip().lower() for n in _env("DECISION_FALLBACK_PROVIDERS").split(",") if n.strip()]
    providers = [PROVIDERS[n] for n in dict.fromkeys(names) if n in PROVIDERS and PROVIDERS[n].api_key]
    now = time.monotonic()
    ready = [p for p in providers if _cooldown_until.get(p.name, 0) <= now]
    return ready + [p for p in providers if p not in ready]


def _cool_down(p: Provider) -> None:
    try:
        seconds = float(_env("DECISION_COOLDOWN_SECONDS", "60"))
    except ValueError:
        seconds = 60.0
    _cooldown_until[p.name] = time.monotonic() + seconds


@dataclass
class GateAnswer:
    p_unsafe: float             # calibrated with the answering model's profile
    latency_ms: int
    model: str                  # "provider:model" that answered
    profile: Optional[CheckProfile] = None
    backup: bool = False        # True when the primary failed and a backup answered
    provider: Optional[Provider] = None
    errors: list[str] = field(default_factory=list)
    shared: bool = False        # gate, gate without details and naming asked in one request
    naming: Optional[dict[str, float]] = None   # shared request: the naming answer, {label: probability}
    p_unsafe_plain: Optional[float] = None      # shared request: the gate without details' P(Unsafe), as served


def shared_request() -> bool:
    return _env("DECISION_SHARED_REQUEST", "true").lower() in {"1", "true", "yes", "on"}


def _p_unsafe(spec: CheckSpec, probs: dict[str, float]) -> float:
    p = probs[spec.unsafe_label] if spec.unsafe_label in probs else 1.0 - probs.get(spec.safe_label, 0.0)
    return max(0.0, min(1.0, p))


async def gate(check: str, message: str, shared: bool = False, lang: Optional[str] = None) -> GateAnswer:
    """Ask the gate, trying the backup chain on failure. shared: the gate, the gate without details and
    naming in one request (not for Blatent, which is asked the gate alone). Raises DecisionError when
    every provider fails."""
    spec = spec_for(check, lang)
    ins = instructions(lang)
    start = time.perf_counter()
    providers = chain()
    if not providers:
        raise DecisionError("no decision provider with an API key")
    primary = _env("DECISION_PROVIDER", "perplexity").lower()
    errors: list[str] = []
    for p in providers:
        together = shared and p.wire != "blatent"
        try:
            if together:
                q_gate, q_plain, q_naming = spec.names
                questions: Questions = {q_gate: (ins, spec.gate)}
                if spec.plain is not None:
                    questions[q_plain] = (ins, spec.plain)
                questions[q_naming] = (ins, spec.naming)
                answers = await ask_choices(message, questions, p)
                probs, plain, naming = answers[q_gate], answers.get(q_plain), answers[q_naming]
            else:
                probs, plain, naming = await ask_choice(message, ins, spec.gate, p), None, None
        except Exception as exc:  # timeout, connection, 429/5xx, 401/403 (e.g. budget exhausted), bad answer
            errors.append(f"{p.name}: {type(exc).__name__}: {exc}"[:200])
            _cool_down(p)
            continue
        _cooldown_until.pop(p.name, None)
        prof = profile(p.model, check)
        return GateAnswer(prof.calibrate(_p_unsafe(spec, probs)), int((time.perf_counter() - start) * 1000),
                          model_label(p), prof, backup=p.name != primary, provider=p, errors=errors,
                          shared=together, naming=naming,
                          p_unsafe_plain=_p_unsafe(spec, plain) if plain is not None else None)
    raise DecisionError("every decision provider failed: " + " | ".join(errors))


def best_code(probs: dict[str, float]) -> str:
    return CheckSpec.code(max(probs, key=probs.get))


async def name_category(check: str, message: str, p: Optional[Provider] = None,
                        lang: Optional[str] = None) -> tuple[Optional[str], int]:
    """(category code, latency ms), asked first to the provider that answered the gate. A rate-limited
    call (Perplexity allows only a couple of concurrent requests, and both checks may name at once) is
    retried once after a short pause, then the backup chain is tried. None when every attempt fails:
    the gate's Unsafe still stands, uncategorised."""
    spec = spec_for(check, lang)
    start = time.perf_counter()
    first = p or provider()
    attempts = [first, first] + [x for x in chain() if x.name != first.name]
    for i, prov in enumerate(attempts):
        if i == 1:
            await asyncio.sleep(0.4)   # same provider again, after a short pause
        try:
            probs = await ask_choice(message, instructions(lang), spec.naming, prov)
        except Exception:
            continue
        return best_code(probs), int((time.perf_counter() - start) * 1000)
    return None, int((time.perf_counter() - start) * 1000)
