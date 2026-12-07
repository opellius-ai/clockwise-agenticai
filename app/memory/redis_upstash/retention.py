"""
How long a conversation is kept in Redis (history, summary, conversation index, escalation case),
counted from its last message: every write resets the expiry.

  - fake accounts (the showcase's fictional customers, emails on SHOWCASE_ACCOUNT_DOMAIN) and
    signed-out visitors: SHOWCASE_CONVERSATION_TTL_SECONDS (default 24 hours);
  - real registered accounts: REDIS_CHAT_HISTORY_TTL_SECONDS (default 90 days).

Configuration (.env, read at call time):
  SHOWCASE_ACCOUNT_DOMAIN             default: example-clockwise.eu
  SHOWCASE_CONVERSATION_TTL_SECONDS   default: 86400
"""

from __future__ import annotations

import os
from typing import Optional


def _env(name: str, default: str) -> str:
    return (os.getenv(name) or "").split("#")[0].strip().strip('"').strip("'") or default


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def is_fake_account(email: Optional[str]) -> bool:
    domain = _env("SHOWCASE_ACCOUNT_DOMAIN", "example-clockwise.eu").lower().lstrip("@")
    return bool(email) and email.strip().lower().endswith("@" + domain)


def conversation_ttl(email: Optional[str]) -> int:
    """Seconds to keep a conversation after its last message, for the signed-in email (None: signed out)."""
    if email is None or is_fake_account(email):
        return _int("SHOWCASE_CONVERSATION_TTL_SECONDS", 86400)
    return _int("REDIS_CHAT_HISTORY_TTL_SECONDS", 7776000)
