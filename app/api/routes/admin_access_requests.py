"""
Admin review for access-key requests submitted via the public gate page's
"Don't have an access key? Request one" form (see POST /api/access/request).
Every route requires the X-Admin-Key header (see app/api/admin_access.py).

Approving a request creates a real row in clockwise.access_keys — with an
expiry the admin chooses (validitySeconds; omit for no expiry) — and emails
it to the requestor. Rejecting just marks the request closed; nothing is
sent.
"""

from __future__ import annotations

import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.admin_access import require_admin
from app.api.email import send_email
from app.db.postgres.repositories import access_keys as keys_repo
from app.db.postgres.repositories import access_requests as requests_repo

router = APIRouter(
    prefix="/admin/access-requests",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


class AccessRequestOut(BaseModel):
    id: int
    name: Optional[str] = None
    email: str
    requestedAt: str
    status: str
    reviewedAt: Optional[str] = None
    issuedKeyId: Optional[int] = None


class ApproveInput(BaseModel):
    validitySeconds: Optional[int] = None


def _to_out(row: dict) -> AccessRequestOut:
    return AccessRequestOut(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        requestedAt=str(row["requested_at"]),
        status=row["status"],
        reviewedAt=str(row["reviewed_at"]) if row["reviewed_at"] else None,
        issuedKeyId=row["issued_key_id"],
    )


@router.get("", response_model=list[AccessRequestOut])
def list_access_requests() -> list[AccessRequestOut]:
    return [_to_out(r) for r in requests_repo.list_requests()]


@router.post("/{request_id}/approve", response_model=AccessRequestOut)
def approve_request(request_id: int, body: ApproveInput) -> AccessRequestOut:
    req = requests_repo.get_request(request_id)
    if req is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    if req["status"] != "pending":
        raise HTTPException(status_code=409, detail="Request has already been reviewed.")

    new_value = secrets.token_hex(24)
    label = req["name"] or req["email"]
    key_row = keys_repo.create_key(new_value, label, body.validitySeconds)

    updated = requests_repo.mark_approved(request_id, key_row["id"])
    if updated is None:
        # Lost a race with another admin action on the same request — the key
        # row above still exists (orphaned but harmless, disableable from the
        # keys list) rather than risk issuing two keys for one request.
        raise HTTPException(status_code=409, detail="Request has already been reviewed.")

    if body.validitySeconds:
        days = round(body.validitySeconds / 86400, 1)
        validity_line = f"This key is valid for {days} day(s) from now."
    else:
        validity_line = "This key does not expire."

    send_email(
        to=req["email"],
        subject="Your Clockwise access key",
        text=(
            f"Your request for access to the Clockwise portfolio case study has been approved.\n\n"
            f"Access key: {new_value}\n\n"
            f"Use it directly: https://clockwise.opelliusai.com/?access_key={new_value}\n"
            f"Or enter it on the gate page at https://clockwise.opelliusai.com/\n\n"
            f"{validity_line}"
        ),
    )

    return _to_out(updated)


@router.post("/{request_id}/reject", response_model=AccessRequestOut)
def reject_request(request_id: int) -> AccessRequestOut:
    updated = requests_repo.mark_rejected(request_id)
    if updated is None:
        req = requests_repo.get_request(request_id)
        if req is None:
            raise HTTPException(status_code=404, detail="Request not found.")
        raise HTTPException(status_code=409, detail="Request has already been reviewed.")
    return _to_out(updated)
