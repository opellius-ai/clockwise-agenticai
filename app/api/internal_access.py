"""
Internal service auth — a fourth trust domain, separate from customer auth
(JWT_SECRET_KEY), the site-wide gate (SITE_ACCESS_SECRET_KEY), and the admin
key (ADMIN_API_KEY). Identifies requests from our own MCP server process
(app/mcp/server/mcp_server.py, backend_headers()) rather than an
arbitrary internet caller, via the X-API-Key header.

This does NOT identify which customer a request is for — it only proves the
caller is our own trusted backend-to-backend process. Endpoints that accept
this key instead of a customer JWT must still get the customer's identity
from somewhere the caller can't spoof (e.g. a CrewAI tool's verified_email,
bound server-side before the LLM ever sees it — see crewai_crew_builder.py).
"""

from __future__ import annotations

import os
import secrets
from typing import Optional


def internal_service_key() -> str:
    return os.getenv("INTERNAL_SERVICE_API_KEY") or os.getenv("BACKEND_API_KEY") or ""


def verify_internal_service_key(provided: Optional[str]) -> bool:
    real = internal_service_key()
    if not real or not provided:
        return False
    return secrets.compare_digest(provided, real)
