"""
Transactional email via Resend — backs the access-key request/approval flow
(admin gets notified of a new request; the requestor gets the key once
approved) and the "a site-access key was just used" notification.

Until RESEND_FROM_EMAIL's domain is verified in Resend, sends are restricted
to the Resend account's own registered email (sandbox mode) — see
https://resend.com/domains.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)

_API_URL = "https://api.resend.com/emails"

_KEYS_ADMIN_URL = "https://clockwise.opelliusai.com/system/access-keys"


def _api_key() -> str:
    return os.getenv("RESEND_API_KEY", "")


def from_address() -> str:
    return os.getenv("RESEND_FROM_EMAIL", "Clockwise <onboarding@resend.dev>")


def admin_notify_email() -> str:
    return os.getenv("ADMIN_NOTIFY_EMAIL", "")


def key_use_notify_mode() -> str:
    """How to notify on a site-access key redemption, from NOTIFY_ON_KEY_USE:
    'all' (every redemption, the default), 'first' (only the first use of each
    key), or 'off'. 'true'/'false' are accepted as aliases for all/off."""
    raw = os.getenv("NOTIFY_ON_KEY_USE", "all").strip().lower()
    if raw in {"off", "false", "no", "0", "none"}:
        return "off"
    if raw in {"first", "first-use", "first_only", "firstonly"}:
        return "first"
    return "all"


def notify_key_used(
    *,
    key_id: int,
    label: Optional[str],
    use_count: int,
    first_used_at: Any,
    last_used_at: Any,
    expires_at: Any,
    client_ip: Optional[str] = None,
) -> bool:
    """Best-effort 'a site-access key was just redeemed' notice to
    ADMIN_NOTIFY_EMAIL. A redemption is when a visitor presents ?access_key=
    and it's checked against clockwise.access_keys — not every subsequent
    cookie-authenticated request — so this fires at most about once per
    visitor per SITE_ACCESS_TTL_SECONDS. use_count is post-increment, so
    use_count <= 1 is the first use. The bootstrap SITE_ACCESS_API_KEY is
    never redeemed through this path, so it is never notified on."""
    mode = key_use_notify_mode()
    first_use = use_count <= 1
    if mode == "off" or (mode == "first" and not first_use):
        return False

    to = admin_notify_email()
    if not to:
        logger.warning("ADMIN_NOTIFY_EMAIL not set — skipping key-use notification")
        return False

    name = label or "(no label)"
    which = label or f"key #{key_id}"
    if first_use:
        subject = f"Clockwise access key used for the first time — {which}"
        headline = "used for the first time"
    else:
        subject = f"Clockwise access key used again — {which}"
        headline = f"used again — {use_count} times in total"
    text = "\n".join(
        [
            f"A Clockwise site-access key was just {headline}.",
            "",
            f"Key:         {name}",
            f"Key ID:      {key_id}",
            f"Redeemed at: {last_used_at}",
            f"First used:  {first_used_at}",
            f"Total uses:  {use_count}",
            f"Key expires: {expires_at if expires_at else 'never'}",
            f"Visitor IP:  {client_ip or 'unknown'}",
            "",
            f"Manage or disable this key: {_KEYS_ADMIN_URL}",
        ]
    )
    return send_email(to=to, subject=subject, text=text)


def send_email(to: str, subject: str, text: str) -> bool:
    """Best-effort send — returns False (and logs) rather than raising, so a
    Resend outage or sandbox restriction never breaks the request/approval
    flow itself, only the notification/delivery step."""
    api_key = _api_key()
    if not api_key:
        logger.warning("RESEND_API_KEY not set — skipping email to %s", to)
        return False

    try:
        response = requests.post(
            _API_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"from": from_address(), "to": [to], "subject": subject, "text": text},
            timeout=10,
        )
        if response.status_code >= 400:
            logger.error("Resend send to %s failed: %s %s", to, response.status_code, response.text)
            return False
        return True
    except requests.RequestException:
        logger.exception("Resend send to %s failed", to)
        return False
