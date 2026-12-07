"""
Admin auth for the hidden access-key management page — a third, separate
trust domain from customer auth (JWT_SECRET_KEY) and the site-wide gate
(SITE_ACCESS_SECRET_KEY / SITE_ACCESS_API_KEY). Checked via the X-Admin-Key
header on every /api/admin/* request.
"""

from __future__ import annotations

import os
import secrets
from typing import Annotated, Optional

from fastapi import Header, HTTPException


def admin_key() -> str:
    return os.getenv("ADMIN_API_KEY", "")


def verify_admin_key(provided: Optional[str]) -> bool:
    real = admin_key()
    if not real or not provided:
        return False
    return secrets.compare_digest(provided, real)


async def require_admin(x_admin_key: Annotated[Optional[str], Header()] = None) -> None:
    if not verify_admin_key(x_admin_key):
        raise HTTPException(status_code=401, detail="Invalid or missing admin key.")
