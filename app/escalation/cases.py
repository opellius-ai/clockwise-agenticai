"""
Open escalation cases, one per conversation: a risk case that must be verified before a specialist
takes over (e.g. a parcel marked delivered but not received) stays open across turns while the agent
collects the facts. Stored in Upstash Redis next to the conversation history, with the same lifetime
(retention.conversation_ttl: 24 hours for fake accounts and signed-out visitors); an in-process store takes over when Redis is unreachable.

A case: {"type": "lost_shipment", "status": "verifying" | "escalated", "opened": iso time,
         "turns": follow-up turns since it opened, "done": [checklist items satisfied],
         "damaged": bool (lost_shipment: arrived damaged rather than not received),
         "order": order number once identified}
It holds codes only, never the customer's text.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)
_local: dict[str, str] = {}
_redis = None


def _ttl() -> int:
    try:
        return int((os.getenv("REDIS_CHAT_HISTORY_TTL_SECONDS") or "7776000").split("#")[0].strip())
    except ValueError:
        return 7776000


def _key(conversation_id: str) -> str:
    return f"escalation_case:{conversation_id}"


def _client():
    global _redis
    if _redis is None:
        from upstash_redis import Redis
        _redis = Redis(url=os.getenv("UPSTASH_REDIS_REST_URL"), token=os.getenv("UPSTASH_REDIS_REST_TOKEN"))
    return _redis


def _get(key: str) -> Optional[str]:
    try:
        return _client().get(key)
    except Exception as exc:
        logger.warning("escalation cases: Redis unavailable (%s); using the in-process store", type(exc).__name__)
        return _local.get(key)


def _set(key: str, value: Optional[str], ttl: Optional[int] = None) -> None:
    try:
        if value is None:
            _client().delete(key)
        else:
            _client().set(key, value, ex=ttl or _ttl())
        return
    except Exception as exc:
        logger.warning("escalation cases: Redis unavailable (%s); using the in-process store", type(exc).__name__)
    if value is None:
        _local.pop(key, None)
    else:
        _local[key] = value


async def load(conversation_id: str) -> Optional[dict]:
    if not conversation_id:
        return None
    raw = await asyncio.get_running_loop().run_in_executor(None, _get, _key(conversation_id))
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


async def save(conversation_id: str, case: Optional[dict], ttl: Optional[int] = None) -> None:
    """Store the case, or delete it when None. ttl: the conversation's (retention.conversation_ttl)."""
    if not conversation_id:
        return
    value = json.dumps(case) if case is not None else None
    await asyncio.get_running_loop().run_in_executor(None, _set, _key(conversation_id), value, ttl)
