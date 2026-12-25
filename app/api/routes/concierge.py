"""
Concierge endpoints. /chat runs the Simple, HyDE and Multi-Query RAG pipelines in parallel
and returns all three answers (comparison only); /agent is the live concierge. Chain and retriever are initialized once at app startup
via the lifespan stored in app.state.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel

from app.vectorstore.retrieval.simple_rag import ask_question
from app.vectorstore.retrieval.hyde import ask_question_hyde
from app.vectorstore.retrieval.multi_query import ask_question_multi_query
from app.agents.customer_support_agent.crewai_crew_builder import (
    agent_model_chain,
    build_crew,
    model_display_name,
    resolve_agent_model_name,
    withheld_placeholder,
)
from app.api.security import get_optional_user
from app.api import usage_limits
from app.guardrails import agent_guard, llama_guard, safeguard
from app.escalation import check as escalation
from app.memory.redis_upstash import retention
from app.models.product import SuggestedProduct

from app.memory.redis_upstash.upstash_session import UpstashSession
from app.memory.redis_upstash.conversation_history import (
    append_turn,
    get_history,
    get_summary,
    register_conversation,
    run_summarization,
    set_summary,
    trim_history,
)

router = APIRouter(prefix="/concierge", tags=["concierge"])

_HISTORY_MAX_TOKENS = int(os.getenv("REDIS_HISTORY_MAX_TOKENS", "1500"))

_executor = ThreadPoolExecutor(max_workers=4)

logger = logging.getLogger(__name__)


# Conversation memory is best-effort on the chat path: if Redis is unreachable
# the agent still answers, just without prior context, and the turn is not
# persisted. Session-management endpoints (sessions.py) stay strict on purpose.
async def _load_memory(session_key: str) -> tuple[list[dict], Optional[str], bool]:
    """Return (history, prior_summary, ok). On a Redis failure: ([], None, False)."""
    try:
        history = await get_history(session_key, max_turns=100)
        return history, get_summary(session_key), True
    except Exception as exc:
        logger.warning("Conversation memory unavailable, answering without history: %s: %s",
                       type(exc).__name__, exc)
        return [], None, False


async def _save_turn(session_key: str, session_id: str, conversation_id: str,
                     user_message: Optional[str] = None, reply: Optional[str] = None,
                     ttl: Optional[int] = None) -> None:
    """Persist the exchange and index the conversation; never raises. ttl: retention.conversation_ttl
    (24 hours for the showcase's fake accounts and signed-out visitors)."""
    try:
        if user_message is not None and reply is not None:
            await append_turn(session_key, "user", user_message, ttl)
            await append_turn(session_key, "assistant", reply, ttl)
        register_conversation(session_id, conversation_id, ttl)
    except Exception as exc:
        logger.warning("Could not persist conversation turn: %s: %s", type(exc).__name__, exc)


def _withheld_message(guards: "safeguard.SafeguardOutcome") -> str:
    """What a blocked message leaves in the history: a placeholder, never its text, so a refused
    attack can't seed later turns but a follow-up ("are you sure?") still knows what it answers."""
    return withheld_placeholder(guards.blocking_categories)


def _clean_agent_reply(text: str) -> str:
    text = re.sub(r"\*+", "", text)
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"\s*\n+\s*", " ", text)
    return text.strip()


def _token_count(turns: list[dict]) -> int:
    """Rough estimate: total content chars / 4."""
    return sum(len(t.get("content", "")) for t in turns) // 4


# The Policy tool is the only RAG/knowledge-base path; "Require Sign In" is a
# response signal, not a data tool; everything else reaches structured data
# through the MCP server.
_KNOWLEDGE_BASE_TOOLS = {"Policy Knowledge Base"}
_SIGNAL_TOOLS = {"Require Sign In"}


def _tool_kind(name: str) -> str:
    if name in _KNOWLEDGE_BASE_TOOLS:
        return "knowledge_base"
    if name in _SIGNAL_TOOLS:
        return "signal"
    return "mcp"


def _build_debug_info(crew, debug_calls: list, model: Optional[str] = None) -> "DebugInfo":
    """Build the debug payload from a completed crew run.

    debug_calls is populated by each tool's _traced wrapper (see
    crewai_agent_tools.py). Only the tool name and its kind (MCP vs knowledge
    base) are surfaced — the raw tool inputs and outputs are deliberately
    withheld so the debug panel never exposes query shapes, database rows,
    SKUs, image paths, or other internal structure. What a reviewer needs is
    "a tool ran, which one, and against what", plus the model and token counts.
    """
    tool_calls = [
        ToolCallDebug(tool=call["tool"], kind=_tool_kind(call["tool"]), durationMs=call.get("duration_ms"))
        for call in debug_calls
    ]

    usage = crew.usage_metrics
    return DebugInfo(
        model=model or resolve_agent_model_name(),
        promptTokens=usage.prompt_tokens if usage else 0,
        completionTokens=usage.completion_tokens if usage else 0,
        totalTokens=usage.total_tokens if usage else 0,
        toolCalls=tool_calls,
    )


async def _compress_session(session_key: str, history: list[dict], snapshot_len: int,
                            ttl: Optional[int] = None, prior_summary: Optional[str] = None) -> None:
    """Background task: summarize history, persist summary, trim compressed entries.
    prior_summary is the summary loaded with this history: the new one replaces it, so it is merged in.
    snapshot_len is the Redis list length at the time the snapshot was taken.
    ltrim(key, snapshot_len, -1) drops the compressed entries while preserving
    any turns appended to the list after the snapshot (i.e. the current turn).
    """
    loop = asyncio.get_event_loop()
    summary = await loop.run_in_executor(_executor, run_summarization, history, prior_summary)
    if summary:
        set_summary(session_key, summary, ttl)
        trim_history(session_key, snapshot_len)


class ConciergeChatInput(BaseModel):
    message: str
    sessionId: str
    conversationId: Optional[str] = None
    verificationToken: Optional[str] = None
    debug: Optional[bool] = False
    # Guardrail strategy for this message. Honoured only in debug mode and when
    # GUARDRAIL_ALLOW_OVERRIDE=true; otherwise GUARDRAIL_STRATEGY applies.
    guardrailStrategy: Optional[Literal["classifier", "agent", "decision", "hybrid"]] = None
    # Decision / hybrid: jev-tests' shared request (gate, gate without details and naming in one
    # call per check). Same rule as guardrailStrategy; otherwise DECISION_SHARED_REQUEST applies.
    guardrailSharedRequest: Optional[bool] = None
    # The site's language: refusals (guardrails, usage limits) are written in it. The agent's own
    # replies follow the language of the message instead.
    language: Optional[Literal["en", "fr"]] = None


class ToolCallDebug(BaseModel):
    # Tool name and kind only — inputs/outputs are intentionally not exposed.
    # See _build_debug_info(). kind is one of: "mcp", "knowledge_base", "signal".
    tool: str
    kind: str
    durationMs: Optional[int] = None      # wall time of the tool call



class BenchmarkReliability(BaseModel):
    # Epistemic vigilance: in the benchmark (jev-tests), this model's `label` answers at or
    # above `atLeast` were right `precision` % of the time, over `answers` answers, out of `total`
    # answers with that label (shown as "188/1,510").
    label: str            # safe | unsafe: the decision model's leaning answer
    atLeast: float
    precision: float
    answers: int
    total: Optional[int] = None


class SafeguardDebug(BaseModel):
    # Verdict only — the guard's raw prompt is never echoed back.
    model: str
    mode: str
    verdict: str
    categories: list[str]
    blocked: bool
    wouldBlock: bool
    latencyMs: int
    # Human-readable names for categories (e.g. GS-1 -> "System or developer
    # prompt exfiltration"); empty when the verdict is safe.
    categoryNames: list[str] = []
    # Which path produced the verdict: "classifier" (LLM guard), "decision"
    # (decision model), "llm" (hybrid deferred to the LLM guard), "agent".
    route: str = "classifier"
    confidence: Optional[float] = None     # decision model's probability for its answer
    decisionModel: Optional[str] = None    # decision model consulted, e.g. perplexity:pplx-decider-v1.2
    # The decision model's P(Unsafe) and the thresholds of its profile (decision_profiles.json):
    # hybrid keeps Safe from P(Safe) >= thresholdSafe and Unsafe from P(Unsafe) >= thresholdUnsafe;
    # the decision strategy says Unsafe from P(Unsafe) >= thresholdUnsafe.
    pUnsafe: Optional[float] = None
    pUnsafePlain: Optional[float] = None   # shared request: the gate without details' P(Unsafe), as served
    thresholdSafe: Optional[float] = None
    thresholdUnsafe: Optional[float] = None
    handoff: Optional[str] = None          # hybrid handed the check to the LLM: "unsure" | "decision_error"
    # thresholdSafe > 1 means never: this model's Safe answers are never kept alone.
    benchmark: Optional[BenchmarkReliability] = None


class GuardrailConfig(BaseModel):
    # The strategy's setup (safeguard.strategy_config): models, and for decision / hybrid the
    # thresholds of the primary decision model per check (Safe is hybrid only).
    strategy: str
    decisionModel: Optional[str] = None
    llm: Optional[str] = None             # hybrid: the LLM a check is handed to when unsure
    contentLlm: Optional[str] = None      # hybrid: set when content falls back to Llama Guard instead
    contentModel: Optional[str] = None    # classifier
    injectionModel: Optional[str] = None  # classifier
    contentSafe: Optional[float] = None
    contentUnsafe: Optional[float] = None
    injectionSafe: Optional[float] = None
    injectionUnsafe: Optional[float] = None
    sharedRequest: Optional[bool] = None  # decision / hybrid: gate, gate without details and naming in one request


class EscalationDebug(BaseModel):
    # The escalation check (app/escalation): codes and probabilities only, never the message.
    mode: str                              # shadow | enforce
    outcome: str                           # autonomous | verify (case being verified) | hitl
    operation: Optional[str] = None
    operationP: Optional[float] = None
    case: Optional[str] = None             # open escalation case, e.g. lost_shipment
    missing: list[str] = []                # checklist items still to verify
    cell: Optional[str] = None             # matrix cell: autonomous | conditional | hitl | if_eligible | by_band | risk
    reasons: list[str] = []
    risks: dict[str, float] = {}           # decision model's P(yes) per risk case
    confirmedRisks: list[str] = []
    valueBand: Optional[str] = None
    orderOwner: Optional[bool] = None
    route: str = "decision"                # decision | decision+llm | llm | failed
    decisionModel: Optional[str] = None
    llm: Optional[str] = None
    latencyMs: int = 0


def _escalation_debug(res: Optional["escalation.EscalationResult"]) -> Optional[EscalationDebug]:
    if res is None:
        return None
    return EscalationDebug(mode=res.mode, outcome=res.outcome, operation=res.operation, operationP=res.operation_p,
                           cell=res.cell, reasons=res.reasons, risks=res.risks, confirmedRisks=res.confirmed_risks,
                           valueBand=res.value_band, orderOwner=res.order_owner, route=res.route,
                           decisionModel=res.decision_model, llm=res.llm_model, latencyMs=res.latency_ms,
                           case=res.case, missing=res.missing)


class DebugInfo(BaseModel):
    model: str
    promptTokens: int
    completionTokens: int
    totalTokens: int
    toolCalls: list[ToolCallDebug]
    safeguard: Optional[SafeguardDebug] = None         # Llama Guard (harmful content)
    promptInjection: Optional[SafeguardDebug] = None   # prompt-injection check
    guardrailStrategy: Optional[str] = None            # classifier | agent | decision | hybrid
    guardrailConfig: Optional[GuardrailConfig] = None
    agentMs: Optional[int] = None                      # agent run, tools included (all attempts)
    escalation: Optional[EscalationDebug] = None       # escalation check (ESCALATION_MODE shadow / enforce)


def _safeguard_debug(decision: Optional[llama_guard.SafeguardDecision]) -> Optional[SafeguardDebug]:
    if decision is None:
        return None
    r = decision.result
    return SafeguardDebug(
        model=r.model, mode=decision.mode, verdict=r.verdict, categories=r.categories,
        blocked=decision.blocked, wouldBlock=decision.would_block, latencyMs=r.latency_ms,
        categoryNames=r.category_names, route=r.route, confidence=r.confidence,
        decisionModel=r.decision_model, pUnsafe=r.p_unsafe,
        pUnsafePlain=getattr(r, "p_unsafe_plain", None), thresholdSafe=r.threshold_safe,
        thresholdUnsafe=r.threshold_unsafe, handoff=r.handoff,
        benchmark=(BenchmarkReliability(label=r.benchmark[0], atLeast=r.benchmark[1], precision=r.benchmark[2],
                                        answers=r.benchmark[3], total=r.benchmark[4] if len(r.benchmark) > 4 else None)
                   if r.benchmark else None),
    )


class AgentReply(BaseModel):
    reply: str
    conversationId: str
    requiresVerification: bool
    escalatedToHuman: bool
    # True when a pre-agent check (Llama Guard and/or the prompt-injection
    # guard) refused the message; the crew never ran. safeguardCategories
    # holds the blocking codes (S1..S14, GS-1..GS-32).
    blocked: bool = False
    safeguardCategories: Optional[list[str]] = None
    debug: Optional[DebugInfo] = None
    suggestedProducts: Optional[list[SuggestedProduct]] = None
    # True when the agent told a not-signed-in customer they need to sign in
    # (see RequireSignInTool) — the reply itself is plain text with no
    # markdown, so this is how the frontend knows to show an actual Sign In
    # button rather than a dead mention of a URL.
    requiresSignIn: bool = False
    # Showcase usage limits (app/api/usage_limits.py): messages left today for this
    # visitor (None = unlimited), the daily limit, and whether this message was refused.
    messagesLeft: Optional[int] = None
    messageLimit: Optional[int] = None
    limitReached: bool = False


_MAX_SUGGESTED_PRODUCTS = 4


def _dedupe_suggested_products(product_calls: list[dict]) -> list[SuggestedProduct]:
    """First-seen-wins dedupe by product id, capped to _MAX_SUGGESTED_PRODUCTS
    — a single turn can call several product tools that return overlapping
    matches (e.g. Product Search then Product Details on the same item)."""
    seen: set[str] = set()
    products: list[SuggestedProduct] = []
    for p in product_calls:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        products.append(SuggestedProduct(**p))
        if len(products) >= _MAX_SUGGESTED_PRODUCTS:
            break
    return products


class ConciergeReply(BaseModel):
    reply: str
    hydeReply: Optional[str] = None
    multiQueryReply: Optional[str] = None
    conversationId: str
    requiresVerification: bool
    escalatedToHuman: bool
    suggestedProducts: Optional[list] = None
    blocked: bool = False
    safeguardCategories: Optional[list[str]] = None
    # Showcase usage limits (app/api/usage_limits.py): messages left today for this
    # visitor (None = unlimited), the daily limit, and whether this message was refused.
    messagesLeft: Optional[int] = None
    messageLimit: Optional[int] = None
    limitReached: bool = False


class QuotaInfo(BaseModel):
    unlimited: bool
    allowed: bool
    messagesLeft: Optional[int] = None
    messageLimit: Optional[int] = None
    reason: Optional[str] = None            # daily | global | burst when not allowed
    maxMessageChars: int


@router.get("/quota", response_model=QuotaInfo)
def concierge_quota(request: Request, sessionId: str = "") -> QuotaInfo:
    """Messages left today for this visitor (nothing is counted)."""
    q = usage_limits.status(usage_limits.visitor_from_request(request, sessionId))
    return QuotaInfo(unlimited=q.unlimited, allowed=q.allowed, messagesLeft=q.messages_left,
                     messageLimit=q.limit, reason=q.reason, maxMessageChars=usage_limits.max_message_chars())


def _check_and_count(body: "ConciergeChatInput", request: Request) -> "usage_limits.QuotaStatus":
    """Reject an over-long message (422), then count the message against the limits."""
    if len(body.message) > usage_limits.max_message_chars():
        raise HTTPException(status_code=422,
                            detail=f"Message too long: {usage_limits.max_message_chars()} characters at most.")
    return usage_limits.consume(usage_limits.visitor_from_request(request, body.sessionId))


def _lang(body: "ConciergeChatInput") -> str:
    return body.language or "en"


def _shared_request(body: "ConciergeChatInput") -> bool:
    return safeguard.resolve_shared(body.guardrailSharedRequest, bool(body.debug))


def _quota_fields(q: "usage_limits.QuotaStatus") -> dict:
    return {"messagesLeft": q.messages_left, "messageLimit": q.limit, "limitReached": not q.allowed}


@router.post("/chat", response_model=ConciergeReply)
async def concierge_chat(body: ConciergeChatInput, request: Request) -> ConciergeReply:
    rag_chain = getattr(request.app.state, "rag_chain", None)
    retriever = getattr(request.app.state, "retriever", None)
    answer_chain = getattr(request.app.state, "answer_chain", None)
    vector_db = getattr(request.app.state, "vector_db", None)

    if rag_chain is None or retriever is None or answer_chain is None or vector_db is None:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")

    conversation_id = body.conversationId or str(uuid.uuid4())

    # Usage limits first: nothing is called for a message over the limits.
    quota = _check_and_count(body, request)
    if not quota.allowed:
        return ConciergeReply(reply=usage_limits.refusal_reply(quota, _lang(body)), conversationId=conversation_id,
                              requiresVerification=False, escalatedToHuman=False, **_quota_fields(quota))

    # Safeguard first: a blocked message never reaches the RAG chains.
    strategy = safeguard.resolve_strategy(body.guardrailStrategy, bool(body.debug))
    if strategy == "agent":  # /chat has no agent to apply the policy: use the classifier
        strategy = "classifier"
    guards = await safeguard.run_safeguards(body.message, None, conversation_id, endpoint="chat",
                                            strategy=strategy, shared=_shared_request(body), lang=_lang(body))
    if guards.blocked:
        return ConciergeReply(
            reply=guards.reply(_lang(body)),
            conversationId=conversation_id,
            requiresVerification=False,
            escalatedToHuman=False,
            blocked=True,
            safeguardCategories=guards.blocking_categories,
            **_quota_fields(quota),
        )

    loop = asyncio.get_event_loop()

    simple_rag_future = loop.run_in_executor(
        _executor,
        lambda: ask_question(question=body.message, rag_chain=rag_chain, show_sources=False),
    )
    hyde_future = loop.run_in_executor(
        _executor,
        lambda: ask_question_hyde(question=body.message, retriever=retriever, answer_chain=answer_chain, show_sources=False),
    )
    multi_query_future = loop.run_in_executor(
        _executor,
        lambda: ask_question_multi_query(question=body.message, vector_db=vector_db, answer_chain=answer_chain, show_sources=False),
    )

    answer, hyde_answer, multi_query_answer = await asyncio.gather(simple_rag_future, hyde_future, multi_query_future)

    return ConciergeReply(
        reply=answer,
        hydeReply=hyde_answer,
        multiQueryReply=multi_query_answer,
        conversationId=conversation_id,
        requiresVerification=False,
        escalatedToHuman=False,
        suggestedProducts=None,
        **_quota_fields(quota),
    )


_AGENT_RAG_MODE = os.getenv("AGENT_RAG_MODE", "hyde")
_AGENT_HISTORY_RAW_TURNS = int(os.getenv("AGENT_HISTORY_RAW_TURNS", "20"))


@router.post("/agent", response_model=AgentReply)
async def concierge_agent(
    body: ConciergeChatInput,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
) -> AgentReply:
    rag_chain    = getattr(request.app.state, "rag_chain",    None)
    retriever    = getattr(request.app.state, "retriever",    None)
    answer_chain = getattr(request.app.state, "answer_chain", None)
    vector_db    = getattr(request.app.state, "vector_db",    None)

    if any(x is None for x in (rag_chain, retriever, answer_chain, vector_db)):
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")

    conversation_id = body.conversationId or str(uuid.uuid4())

    # Usage limits first: nothing is called (guards, history, crew) for a message over the limits.
    quota = _check_and_count(body, request)
    if not quota.allowed:
        return AgentReply(reply=usage_limits.refusal_reply(quota, _lang(body)), conversationId=conversation_id,
                          requiresVerification=False, escalatedToHuman=False, **_quota_fields(quota))

    loop = asyncio.get_event_loop()

    session_key = f"chat:{conversation_id}"
    history, prior_summary, memory_ok = await _load_memory(session_key)

    # The escalation check runs alongside the guardrails (ESCALATION_MODE; None when off). Its result is
    # dropped when the guardrails block the message.
    verified_email = current_user["email"] if current_user else None
    keep_for = retention.conversation_ttl(verified_email)   # how long this conversation is kept
    escalation_task = asyncio.create_task(
        escalation.assess(body.message, history, verified_email, _lang(body), conversation_id))

    # Safeguard first: a blocked message never reaches the crew, its RAG
    # tools, or the MCP server. It is not written to the conversation
    # history either, so a refused message can't seed later turns.
    strategy = safeguard.resolve_strategy(body.guardrailStrategy, bool(body.debug))
    guards = await safeguard.run_safeguards(body.message, history, conversation_id, endpoint="agent",
                                            strategy=strategy, shared=_shared_request(body), lang=_lang(body))
    if guards.blocked:
        escalation_task.cancel()
        await _save_turn(session_key, body.sessionId, conversation_id, _withheld_message(guards), guards.reply(_lang(body)), keep_for)
        blocked_debug = None
        if body.debug:
            blocked_debug = DebugInfo(
                model=guards.model, promptTokens=0, completionTokens=0, totalTokens=0,
                toolCalls=[], safeguard=_safeguard_debug(guards.content),
                promptInjection=_safeguard_debug(guards.injection), guardrailStrategy=strategy,
                guardrailConfig=GuardrailConfig(**safeguard.strategy_config(strategy, guards.shared)),
            )
        return AgentReply(
            reply=guards.reply(_lang(body)),
            conversationId=conversation_id,
            requiresVerification=False,
            escalatedToHuman=False,
            blocked=True,
            safeguardCategories=guards.blocking_categories,
            debug=blocked_debug,
            **_quota_fields(quota),
        )

    # Auto-compress: schedule background summarization; respond immediately this turn.
    # Pass snapshot_len so the background task trims only the compressed entries,
    # preserving the current turn's append_turn calls that run before the response.
    if memory_ok and _token_count(history) >= _HISTORY_MAX_TOKENS:
        background_tasks.add_task(_compress_session, session_key, history, len(history), keep_for,
                                  prior_summary)

    # Pass only the last N raw turns to the crew (summary carries older context).
    # _AGENT_HISTORY_RAW_TURNS defaults to 20 (10 rounds) so conversations shorter
    # than the compression threshold are not silently truncated to 3 rounds.
    if len(history) > _AGENT_HISTORY_RAW_TURNS:
        history = history[-_AGENT_HISTORY_RAW_TURNS:]

    # Enforce: the verdict is needed before the agent runs (it is told how to answer). Shadow: it is
    # collected after the agent and only logged / shown in the debug panel.
    escalation_result: Optional["escalation.EscalationResult"] = None
    if escalation.mode() == "enforce":
        escalation_result = await escalation_task
    escalation_brief = (escalation.agent_brief(escalation_result)
                        if escalation_result is not None and escalation_result.outcome != "autonomous" else None)

    debug_calls: list = []
    product_calls: list = []
    signin_calls: list = []

    side_effects: list = []

    def run_crew(llm_spec: Optional[str]):
        # Each attempt starts with empty sinks, so a failed attempt's tool calls don't leak.
        for sink in (debug_calls, product_calls, signin_calls):
            sink.clear()
        crew = build_crew(
            message=body.message,
            history=history,
            prior_summary=prior_summary,
            rag_mode=_AGENT_RAG_MODE,
            rag_chain=rag_chain,
            retriever=retriever,
            answer_chain=answer_chain,
            vector_db=vector_db,
            verified_email=verified_email,
            debug_calls=debug_calls if body.debug else None,
            product_calls=product_calls,
            signin_calls=signin_calls,
            guard_instructions=agent_guard.instructions() if strategy == "agent" else None,
            llm_spec=llm_spec,
            side_effect_calls=side_effects,
            escalation_brief=escalation_brief,
        )
        return crew.kickoff(), crew

    # The agent's model, then AGENT_FALLBACK_MODELS when a run fails (429, timeout, 5xx...).
    # A run that already placed an order is never re-run: the error is raised instead.
    crew_start = time.perf_counter()
    chain = agent_model_chain()
    agent_model = model_display_name(None)
    for attempt, spec in enumerate(chain):
        try:
            (result, crew) = await loop.run_in_executor(_executor, run_crew, spec)
        except Exception as exc:
            if side_effects or attempt == len(chain) - 1:
                raise
            logger.warning("Agent model %s failed (%s: %s); trying backup %s",
                           model_display_name(spec), type(exc).__name__, str(exc)[:200], chain[attempt + 1])
            continue
        agent_model = model_display_name(spec) + (" (backup)" if attempt else "")
        break
    raw_reply = str(result)

    if strategy == "agent":
        # The agent applied the policy itself: read its GUARD line.
        verdict = agent_guard.parse(raw_reply)
        content, injection = agent_guard.decisions(
            verdict, agent_model, int((time.perf_counter() - crew_start) * 1000))
        guards = safeguard.SafeguardOutcome(content=content, injection=injection, strategy="agent")
        for decision in (content, injection):
            if decision is not None:
                llama_guard.log_decision(decision, conversation_id, "agent")
        raw_reply = verdict.text
        if guards.blocked:
            escalation_task.cancel()
            await _save_turn(session_key, body.sessionId, conversation_id, _withheld_message(guards), guards.reply(_lang(body)), keep_for)
            debug_info = _build_debug_info(crew, debug_calls, agent_model) if body.debug else None
            if debug_info is not None:
                debug_info.safeguard = _safeguard_debug(content)
                debug_info.promptInjection = _safeguard_debug(injection)
                debug_info.guardrailStrategy = strategy
                debug_info.guardrailConfig = GuardrailConfig(**safeguard.strategy_config(strategy, guards.shared))
                debug_info.agentMs = int((time.perf_counter() - crew_start) * 1000)
            return AgentReply(
                reply=guards.reply(_lang(body)),
                conversationId=conversation_id,
                requiresVerification=False,
                escalatedToHuman=False,
                blocked=True,
                safeguardCategories=guards.blocking_categories,
                debug=debug_info,
                **_quota_fields(quota),
            )

    reply = _clean_agent_reply(raw_reply)

    if escalation_result is None:
        try:
            escalation_result = await escalation_task
        except Exception as exc:   # assess never raises; this guards the task itself
            logger.warning("escalation check failed: %s", type(exc).__name__)

    await _save_turn(session_key, body.sessionId, conversation_id, body.message, reply, keep_for)

    debug_info = _build_debug_info(crew, debug_calls, agent_model) if body.debug else None
    if debug_info is not None:
        debug_info.safeguard = _safeguard_debug(guards.content)
        debug_info.promptInjection = _safeguard_debug(guards.injection)
        debug_info.guardrailStrategy = strategy
        debug_info.guardrailConfig = GuardrailConfig(**safeguard.strategy_config(strategy, guards.shared))
        debug_info.agentMs = int((time.perf_counter() - crew_start) * 1000)
        debug_info.escalation = _escalation_debug(escalation_result)
    suggested_products = _dedupe_suggested_products(product_calls) or None

    return AgentReply(
        reply=reply,
        conversationId=conversation_id,
        requiresVerification=False,
        # Enforce only: in shadow mode the verdict is logged but the customer sees no change.
        escalatedToHuman=bool(escalation_result is not None and escalation_result.mode == "enforce"
                              and escalation_result.hitl),
        debug=debug_info,
        suggestedProducts=suggested_products,
        requiresSignIn=bool(signin_calls),
        **_quota_fields(quota),
    )
