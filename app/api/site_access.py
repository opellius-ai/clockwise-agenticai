"""
Application access gate — separate from customer auth (app/api/security.py).

The portfolio page at /showcase and the access-request intake are public. The
rest of the application and its live APIs sit behind an access key + a signed,
time-limited cookie, checked by nginx via auth_request (see
app/api/routes/access.py and the VM's nginx config). This uses its own secret
rather than JWT_SECRET_KEY: the site-access token is validated by nginx across
a much larger exposure surface than the customer-auth JWT, so the two trust
domains are kept apart.

Issue:  create_site_access_session() → signed JWT, no customer identity in it
Verify: verify_site_access_token(token) → bool

A database-backed session embeds the key's id and is checked live against
clockwise.access_keys on every verification, so disabling or deleting that
key revokes every session it already issued, not just future redemptions.
A bootstrap-key session (no DB row to check) isn't covered by this — kill
those by rotating SITE_ACCESS_API_KEY / SITE_ACCESS_SECRET_KEY instead.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from app.db.postgres.repositories import access_keys as access_keys_repo

_SECRET = os.getenv("SITE_ACCESS_SECRET_KEY", "")
_ALGORITHM = "HS256"
_TTL_SECONDS = int(os.getenv("SITE_ACCESS_TTL_SECONDS", str(8 * 3600)))
_API_KEY = os.getenv("SITE_ACCESS_API_KEY", "")
_SESSION_VERSION = 1

if _TTL_SECONDS <= 0:
    raise ValueError("SITE_ACCESS_TTL_SECONDS must be greater than zero")

COOKIE_NAME = "clockwise_site_access"


@dataclass(frozen=True)
class SiteAccessSession:
    token: str
    expires_at: datetime
    max_age: int


def api_key() -> str:
    return _API_KEY


def create_site_access_session(
    key_expires_at: Optional[datetime] = None,
    key_id: Optional[int] = None,
) -> SiteAccessSession:
    """Create a fixed-lifetime browser session.

    A session never lasts longer than SITE_ACCESS_TTL_SECONDS and, for a
    database-backed key, never outlives that key's own expires_at value.
    key_id (None for the bootstrap key) is embedded so verification can
    later confirm the key is still active — see module docstring.
    """
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=_TTL_SECONDS)

    if key_expires_at is not None:
        if key_expires_at.tzinfo is None:
            key_expires_at = key_expires_at.replace(tzinfo=timezone.utc)
        expires_at = min(expires_at, key_expires_at.astimezone(timezone.utc))

    max_age = int((expires_at - now).total_seconds())
    if max_age <= 0:
        raise ValueError("Cannot create a session for an expired access key")

    payload = {
        "scope": "site_access",
        "session_version": _SESSION_VERSION,
        "iat": now,
        "exp": expires_at,
        "key_id": key_id,
    }
    return SiteAccessSession(
        token=jwt.encode(payload, _SECRET, algorithm=_ALGORITHM),
        expires_at=expires_at,
        max_age=max_age,
    )


def verify_site_access_token(token: str) -> bool:
    if not _SECRET or not token:
        return False
    try:
        payload = jwt.decode(
            token,
            _SECRET,
            algorithms=[_ALGORITHM],
            options={"require": ["exp", "iat", "scope", "session_version"]},
        )
    except jwt.InvalidTokenError:
        return False

    # Enforce the currently configured maximum age as well as the JWT's exp.
    # This means lowering SITE_ACCESS_TTL_SECONDS takes effect immediately for
    # sessions issued under an older, longer configuration.
    try:
        issued_at = datetime.fromtimestamp(float(payload["iat"]), timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return False

    age_seconds = (datetime.now(timezone.utc) - issued_at).total_seconds()
    if not (
        payload.get("scope") == "site_access"
        and payload.get("session_version") == _SESSION_VERSION
        and 0 <= age_seconds <= _TTL_SECONDS
    ):
        return False

    # A bootstrap-key session (key_id None) has no DB row to revoke against —
    # rotate SITE_ACCESS_API_KEY/SECRET_KEY to kill those. A database-backed
    # session is checked live so disabling/deleting its key in the admin UI
    # takes effect on the visitor's very next request, not just future
    # redemptions (redeem_if_active already gated those).
    key_id = payload.get("key_id")
    if key_id is not None and not access_keys_repo.is_active(key_id):
        return False

    return True


def site_access_identity(token: str) -> Optional[dict]:
    """{"key_id": <int or None>} for a valid site-access token (None = the bootstrap
    key), None when the token isn't valid. Used to count chat usage per key."""
    if not verify_site_access_token(token):
        return None
    payload = jwt.decode(token, _SECRET, algorithms=[_ALGORITHM])
    return {"key_id": payload.get("key_id")}
