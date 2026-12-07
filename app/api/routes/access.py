"""
Site access gate — GET /access/check, POST /access/request

Called by nginx via auth_request on protected application and API requests
(see the VM's nginx config), and also reachable directly when a visitor
follows a shareable link (https://.../?access_key=...) or submits the static
gate page's form, which redirects to that same URL. The public /showcase page
and its frontend assets bypass this check; live application APIs remain
protected, while POST /access/request stays public so visitors can request a
key.

- Valid, unexpired cookie present → 200, no new cookie needed.
- No/invalid cookie but a correct access_key query param → 200, sets a new
  fixed-lifetime cookie valid for at most SITE_ACCESS_TTL_SECONDS and never
  beyond the database key's own expiry.
- Neither → 401 (nginx serves the static gate page instead of the app).

POST /access/request is the static gate page's "Don't have a key? Request
one" form. It has its own nginx location that bypasses auth_request (see
deploy/nginx/clockwise.conf) — a visitor with no key can't reach anything
else behind the gate, including this endpoint, without that carve-out.
"""

from __future__ import annotations

import secrets
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel

from app.api.email import admin_notify_email, notify_key_used, send_email
from app.api.site_access import (
    COOKIE_NAME,
    api_key,
    create_site_access_session,
    verify_site_access_token,
)
from app.db.postgres.repositories import access_keys as access_keys_repo
from app.db.postgres.repositories import access_requests as access_requests_repo

router = APIRouter(prefix="/access", tags=["access"])


def _client_ip(request: Request) -> Optional[str]:
    """The visitor's IP. nginx's auth_request subrequest reaches this endpoint
    from localhost, so this depends on the forwarding headers that location
    sets (see deploy/nginx/clockwise.conf) — without them the IP is unknown,
    which the notification renders as such. X-Real-IP is nginx's own
    $remote_addr (it overrides any client-sent value); X-Forwarded-For is a
    fallback and its rightmost hop is the one nginx observed."""
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip() or None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip() or None
    return request.client.host if request.client else None


@router.get("/check")
def check_access(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    access_key: Optional[str] = None,
) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if token and verify_site_access_token(token):
        return {"ok": True}

    if access_key:
        real_key = api_key()
        is_bootstrap_key = bool(real_key) and secrets.compare_digest(access_key, real_key)
        redemption = None if is_bootstrap_key else access_keys_repo.redeem_if_active(access_key)
        if is_bootstrap_key or redemption is not None:
            try:
                session = create_site_access_session(
                    redemption["expires_at"] if redemption is not None else None,
                    key_id=redemption["id"] if redemption is not None else None,
                )
            except ValueError:
                raise HTTPException(status_code=401, detail="The access key has expired.")
            response.set_cookie(
                COOKIE_NAME,
                session.token,
                max_age=session.max_age,
                expires=session.expires_at,
                httponly=True,
                secure=True,
                samesite="lax",
                path="/",
            )
            if redemption is not None:
                # After the response is returned — Resend's HTTP call must not
                # add latency to nginx's auth_request, which blocks the
                # visitor's page load until this endpoint answers.
                background_tasks.add_task(
                    notify_key_used,
                    key_id=redemption["id"],
                    label=redemption["label"],
                    use_count=redemption["use_count"],
                    first_used_at=redemption["first_used_at"],
                    last_used_at=redemption["last_used_at"],
                    expires_at=redemption["expires_at"],
                    client_ip=_client_ip(request),
                )
            return {"ok": True}

    raise HTTPException(status_code=401, detail="A valid access key is required.")


class AccessRequestInput(BaseModel):
    name: Optional[str] = None
    email: str


@router.post("/request")
def request_access(body: AccessRequestInput) -> dict:
    email = body.email.strip()
    if "@" not in email or len(email) > 254:
        raise HTTPException(status_code=422, detail="A valid email address is required.")

    row = access_requests_repo.create_request(body.name.strip() if body.name else None, email)

    admin_email = admin_notify_email()
    if admin_email:
        send_email(
            to=admin_email,
            subject=f"Clockwise access request — {body.name or email}",
            text=(
                f"New access request for clockwise.opelliusai.com:\n\n"
                f"Name:  {body.name or '(not given)'}\n"
                f"Email: {email}\n"
                f"Requested: {row['requested_at']}\n\n"
                f"Review at https://clockwise.opelliusai.com/system/access-keys"
            ),
        )

    return {"ok": True}
