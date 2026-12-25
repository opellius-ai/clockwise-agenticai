"""
Session management endpoints for context optimization.

GET    /api/sessions/{session_id}/summary  — current compressed context + raw turn count
POST   /api/sessions/{session_id}/renew   — summarize history → store summary → clear turns
DELETE /api/sessions/{session_id}         — wipe history and summary from Redis
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from upstash_redis import Redis
import os

from app.api.security import get_optional_user
from app.memory.redis_upstash.conversation_history import (
    clear_history,
    get_history,
    get_summary,
    get_user_conversations,
    run_summarization,
    set_summary,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])

_redis = Redis(
    url=os.getenv("UPSTASH_REDIS_REST_URL"),
    token=os.getenv("UPSTASH_REDIS_REST_TOKEN"),
)

_executor = ThreadPoolExecutor(max_workers=2)


def _history_key(session_id: str) -> str:
    return f"chat:{session_id}"


def _check_session_ownership(session_id: str, current_user: Optional[dict]) -> None:
    """Anonymous sessionIds (getSessionId(), a random UUID) are themselves
    high-entropy bearer credentials — safe to trust without a login. A
    signed-in customer's sessionId is `customer-{customerId}` (see
    src/lib/session.ts) so it follows them across devices, but that also
    means it's a guessable sequential id, not a secret — so that form
    requires proof the caller actually is that customer."""
    if not session_id.startswith("customer-"):
        return
    if not current_user or session_id != f"customer-{current_user['customer_id']}":
        raise HTTPException(status_code=403, detail="Not authorized for this session.")


# ── Response models ───────────────────────────────────────────────────────────

class SummaryResponse(BaseModel):
    session_id: str
    summary: Optional[str]
    history_turns: int


class RenewResponse(BaseModel):
    session_id: str
    summary: str
    turns_compressed: int


class DeleteResponse(BaseModel):
    session_id: str
    deleted: bool


class ConversationHistory(BaseModel):
    conversation_id: str
    turns: list[dict]


class UserHistoryResponse(BaseModel):
    session_id: str
    conversations: list[ConversationHistory]
    total_turns: int


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/{session_id}/summary", response_model=SummaryResponse)
async def get_session_summary(
    session_id: str,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
) -> SummaryResponse:
    """Return the stored summary and current raw turn count for a session."""
    _check_session_ownership(session_id, current_user)
    history_key = _history_key(session_id)
    summary = get_summary(history_key)
    history = await get_history(history_key, max_turns=100)
    return SummaryResponse(
        session_id=session_id,
        summary=summary,
        history_turns=len(history),
    )


@router.post("/{session_id}/renew", response_model=RenewResponse)
async def renew_session(
    session_id: str,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
) -> RenewResponse:
    """
    Compress conversation history into a summary using the local summarization model,
    persist the summary in Redis, and clear the raw turn list.

    Called when raw history exceeds REDIS_HISTORY_MAX_TOKENS, or when the agent
    explicitly starts a fresh context window while keeping session continuity.
    """
    _check_session_ownership(session_id, current_user)
    history_key = _history_key(session_id)
    history = await get_history(history_key, max_turns=100)

    if not history:
        raise HTTPException(status_code=404, detail="No history found for this session")

    loop = asyncio.get_event_loop()
    # The new summary replaces the stored one, so the stored one is merged into it.
    summary = await loop.run_in_executor(_executor, run_summarization, history, get_summary(history_key))

    if not summary:
        raise HTTPException(status_code=502, detail="Summarization model returned an empty response")

    set_summary(history_key, summary)
    await clear_history(history_key)

    return RenewResponse(
        session_id=session_id,
        summary=summary,
        turns_compressed=len(history),
    )


@router.delete("/{session_id}", response_model=DeleteResponse)
async def delete_session(
    session_id: str,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
) -> DeleteResponse:
    """Delete raw history and summary for a session."""
    _check_session_ownership(session_id, current_user)
    history_key = _history_key(session_id)
    _redis.delete(history_key)
    _redis.delete(f"{history_key}:summary")
    return DeleteResponse(session_id=session_id, deleted=True)


@router.get("/user/{session_id}/history", response_model=UserHistoryResponse)
async def get_user_history(
    session_id: str,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
) -> UserHistoryResponse:
    """
    Return the full raw conversation history for a customer (support agent view).
    Aggregates all conversations registered under the customer's sessionId.
    Returns raw turns only — no summaries.
    """
    _check_session_ownership(session_id, current_user)
    conversation_ids = get_user_conversations(session_id)
    conversations = []
    total_turns = 0

    for conv_id in conversation_ids:
        turns = await get_history(_history_key(conv_id), max_turns=1000)
        conversations.append(ConversationHistory(conversation_id=conv_id, turns=turns))
        total_turns += len(turns)

    return UserHistoryResponse(
        session_id=session_id,
        conversations=conversations,
        total_turns=total_turns,
    )
