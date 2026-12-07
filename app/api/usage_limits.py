"""
Chat usage limits for the showcase: how many messages a visitor may send, so the
demo can't be abused or run up the model bill.

  per visitor  CHAT_DAILY_LIMIT_PER_KEY messages per UTC day per site-access key
               (the key_id in the clockwise_site_access cookie). The owner's
               bootstrap key (key_id None) is unlimited and not counted.
  global       CHAT_GLOBAL_DAILY_LIMIT messages per UTC day across all visitors.
  burst        CHAT_BURST_PER_MINUTE messages per minute per visitor.

A request without a valid site-access cookie (direct calls on the server, local
development) is counted per sessionId. Blocked and refused messages count too:
the guardrails still ran. Counters live in Upstash Redis (atomic INCR, keys
expire on their own); if Redis is unreachable, an in-process counter takes over
so the limits still hold.

Configuration (.env):
  CHAT_LIMITS_ENABLED        true | false                       (default: true)
  CHAT_DAILY_LIMIT_PER_KEY   (default: 30)
  CHAT_GLOBAL_DAILY_LIMIT    (default: 300)
  CHAT_BURST_PER_MINUTE      (default: 6)
  CHAT_MAX_MESSAGE_CHARS     longest accepted message           (default: 1000)
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from app.api.site_access import COOKIE_NAME, site_access_identity

logger = logging.getLogger(__name__)


def _int(name: str, default: int) -> int:
    try:
        return int((os.getenv(name) or "").split("#")[0].strip() or default)
    except ValueError:
        return default


def enabled() -> bool:
    return (os.getenv("CHAT_LIMITS_ENABLED") or "true").split("#")[0].strip().lower() not in {"0", "false", "no", "off"}


def daily_limit() -> int:
    return _int("CHAT_DAILY_LIMIT_PER_KEY", 30)


def global_limit() -> int:
    return _int("CHAT_GLOBAL_DAILY_LIMIT", 300)


def burst_limit() -> int:
    return _int("CHAT_BURST_PER_MINUTE", 6)


def max_message_chars() -> int:
    return _int("CHAT_MAX_MESSAGE_CHARS", 1000)


@dataclass
class QuotaStatus:
    allowed: bool
    unlimited: bool = False
    messages_left: Optional[int] = None     # today, for this visitor
    limit: Optional[int] = None             # daily limit for this visitor
    reason: Optional[str] = None            # "daily" | "global" | "burst" when not allowed
    retry_after_seconds: Optional[int] = None


# ── Who is asking ─────────────────────────────────────────────────────────────
def visitor_id(cookie_token: Optional[str], session_id: str) -> Optional[str]:
    """"key:<id>" for a site-access key, None for the owner's bootstrap key (unlimited),
    "session:<id>" without a valid site-access cookie."""
    identity = site_access_identity(cookie_token) if cookie_token else None
    if identity is not None:
        key_id = identity.get("key_id")
        return None if key_id is None else f"key:{key_id}"
    return f"session:{session_id or 'anonymous'}"


def visitor_from_request(request, session_id: str) -> Optional[str]:
    cookies = getattr(request, "cookies", None) or {}
    return visitor_id(cookies.get(COOKIE_NAME), session_id)


# ── Counters (Upstash Redis, in-process fallback) ─────────────────────────────
_redis = None
_local: dict[str, tuple[int, float]] = {}
_local_lock = threading.Lock()
_last_warning = 0.0


def _get_redis():
    global _redis
    if _redis is None:
        from upstash_redis import Redis
        _redis = Redis(url=os.getenv("UPSTASH_REDIS_REST_URL"), token=os.getenv("UPSTASH_REDIS_REST_TOKEN"))
    return _redis


def _local_incr(key: str, by: int, ttl: int) -> int:
    now = time.time()
    with _local_lock:
        value, expires = _local.get(key, (0, now + ttl))
        if expires <= now:
            value, expires = 0, now + ttl
        value += by
        _local[key] = (value, expires)
        return value


def _incr(key: str, by: int, ttl: int) -> int:
    try:
        r = _get_redis()
        value = int(r.incrby(key, by))
        if by > 0 and value == by:
            r.expire(key, ttl)
        return value
    except Exception as exc:
        global _last_warning
        if time.time() - _last_warning > 60:   # once a minute, not on every count
            _last_warning = time.time()
            logger.warning("Usage counter in Redis unavailable (%s: %s); using in-process counter",
                           type(exc).__name__, str(exc)[:120])
        return _local_incr(key, by, ttl)


def _get(key: str) -> int:
    try:
        value = _get_redis().get(key)
        return int(value) if value else 0
    except Exception:
        value, expires = _local.get(key, (0, 0))
        return value if expires > time.time() else 0


def _day() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def _seconds_to_midnight() -> int:
    now = datetime.now(timezone.utc)
    return int(86400 - (now.hour * 3600 + now.minute * 60 + now.second))


def _keys(visitor: str) -> tuple[str, str, str]:
    day = _day()
    minute = int(time.time() // 60)
    return (f"chatlimit:{visitor}:{day}", f"chatlimit:global:{day}", f"chatlimit:burst:{visitor}:{minute}")


# ── API ───────────────────────────────────────────────────────────────────────
def status(visitor: Optional[str]) -> QuotaStatus:
    """Messages left today, without counting a message."""
    if visitor is None or not enabled():
        return QuotaStatus(allowed=True, unlimited=True)
    day_key, global_key, _ = _keys(visitor)
    left = max(0, daily_limit() - _get(day_key))
    if _get(global_key) >= global_limit():
        return QuotaStatus(allowed=False, messages_left=0, limit=daily_limit(), reason="global",
                           retry_after_seconds=_seconds_to_midnight())
    return QuotaStatus(allowed=left > 0, messages_left=left, limit=daily_limit(),
                       reason=None if left > 0 else "daily",
                       retry_after_seconds=None if left > 0 else _seconds_to_midnight())


def consume(visitor: Optional[str]) -> QuotaStatus:
    """Count one message if every limit allows it; otherwise count nothing and say which limit."""
    if visitor is None or not enabled():
        return QuotaStatus(allowed=True, unlimited=True)
    day_key, global_key, burst_key = _keys(visitor)
    limit = daily_limit()

    burst = _incr(burst_key, 1, 120)
    if burst > burst_limit():
        _incr(burst_key, -1, 120)
        return QuotaStatus(allowed=False, messages_left=max(0, limit - _get(day_key)), limit=limit,
                           reason="burst", retry_after_seconds=60 - int(time.time() % 60))

    used = _incr(day_key, 1, 2 * 86400)
    if used > limit:
        _incr(day_key, -1, 2 * 86400)
        _incr(burst_key, -1, 120)
        return QuotaStatus(allowed=False, messages_left=0, limit=limit, reason="daily",
                           retry_after_seconds=_seconds_to_midnight())

    total = _incr(global_key, 1, 2 * 86400)
    if total > global_limit():
        _incr(global_key, -1, 2 * 86400)
        _incr(day_key, -1, 2 * 86400)
        _incr(burst_key, -1, 120)
        return QuotaStatus(allowed=False, messages_left=max(0, limit - used + 1), limit=limit, reason="global",
                           retry_after_seconds=_seconds_to_midnight())

    return QuotaStatus(allowed=True, messages_left=max(0, limit - used), limit=limit)


_REPLIES = {
    "daily": "You've used today's {limit} messages for this demo. Your quota resets at midnight UTC.",
    "global": "The demo has reached its message limit for today. Please come back tomorrow.",
    "burst": "You're sending messages a little fast. Please wait a moment and try again.",
}


_REPLIES_FR = {
    "daily": "Vous avez utilisé les {limit} messages du jour pour cette démo. Votre quota se réinitialise à minuit UTC.",
    "global": "La démo a atteint sa limite de messages pour aujourd'hui. Revenez demain.",
    "burst": "Vous envoyez des messages un peu vite. Patientez un instant, puis réessayez.",
}


def refusal_reply(q: QuotaStatus, lang: str = "en") -> str:
    replies = _REPLIES_FR if (lang or "").lower().startswith("fr") else _REPLIES
    return replies.get(q.reason or "", replies["global"]).format(limit=q.limit)
