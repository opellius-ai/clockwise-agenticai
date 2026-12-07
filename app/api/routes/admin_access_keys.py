"""
Hidden admin page backend — generate and disable additional site-access
keys. Every route requires the X-Admin-Key header (see app/api/admin_access.py).

The bootstrap key (SITE_ACCESS_API_KEY, env var) is not managed here and
keeps working regardless of what happens to these DB-backed keys.
"""

from __future__ import annotations

import re
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.api.admin_access import require_admin
from app.db.postgres.repositories import access_keys as repo

router = APIRouter(
    prefix="/admin/access-keys",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


class AccessKeyOut(BaseModel):
    id: int
    keyValue: str
    label: Optional[str] = None
    createdAt: str
    disabled: bool
    disabledAt: Optional[str] = None
    firstUsedAt: Optional[str] = None
    lastUsedAt: Optional[str] = None
    useCount: int
    expiresAt: Optional[str] = None


class CreateKeyInput(BaseModel):
    label: Optional[str] = None
    validitySeconds: Optional[int] = None
    # Optional — when supplied, this exact value is stored instead of a
    # generated one (importing a key issued elsewhere, or a recognisable
    # value). Blank / omitted → server generates a random 48-char key.
    keyValue: Optional[str] = None


class DisableInput(BaseModel):
    disabled: bool


class ExtendInput(BaseModel):
    # None clears expires_at entirely (the key never expires); otherwise the
    # number of seconds pushed onto whichever is later of the current expiry
    # or now — see repo.extend_validity.
    extendSeconds: Optional[int] = None


class UseOut(BaseModel):
    usedAt: str


class PurgeOut(BaseModel):
    removed: int
    ids: list[int]


def _to_out(row: dict) -> AccessKeyOut:
    return AccessKeyOut(
        id=row["id"],
        keyValue=row["key_value"],
        label=row["label"],
        createdAt=str(row["created_at"]),
        disabled=row["disabled"],
        disabledAt=str(row["disabled_at"]) if row["disabled_at"] else None,
        firstUsedAt=str(row["first_used_at"]) if row["first_used_at"] else None,
        lastUsedAt=str(row["last_used_at"]) if row["last_used_at"] else None,
        useCount=row["use_count"],
        expiresAt=str(row["expires_at"]) if row["expires_at"] else None,
    )


@router.get("", response_model=list[AccessKeyOut])
def list_access_keys() -> list[AccessKeyOut]:
    return [_to_out(r) for r in repo.list_keys()]


# A hand-supplied key value: unreserved URL characters only (it travels in
# ?access_key=), and long enough not to be guessable — generated keys are 48
# hex chars, 16 is the floor accepted for a chosen one.
_MANUAL_KEY_RE = re.compile(r"\A[A-Za-z0-9._~-]{16,128}\Z")


@router.post("", response_model=AccessKeyOut, status_code=201)
def create_access_key(body: CreateKeyInput) -> AccessKeyOut:
    manual = (body.keyValue or "").strip()
    if manual:
        if not _MANUAL_KEY_RE.match(manual):
            raise HTTPException(
                status_code=422,
                detail="A manual key must be 16–128 characters: letters, digits, . _ ~ or -.",
            )
        new_value = manual
    else:
        new_value = secrets.token_hex(24)
    try:
        row = repo.create_key(new_value, body.label, body.validitySeconds)
    except repo.DuplicateKeyValue:
        raise HTTPException(status_code=409, detail="A key with that value already exists.")
    return _to_out(row)


@router.patch("/{key_id}", response_model=AccessKeyOut)
def set_key_disabled(key_id: int, body: DisableInput) -> AccessKeyOut:
    row = repo.set_disabled(key_id, body.disabled)
    if row is None:
        raise HTTPException(status_code=404, detail="Key not found.")
    return _to_out(row)


# Declared before "/{key_id}" so a DELETE to this exact path isn't parsed as
# a key id.
@router.delete("/disabled", response_model=PurgeOut)
def purge_disabled_access_keys() -> PurgeOut:
    """Hard-delete every disabled key. The env-var master key
    (SITE_ACCESS_API_KEY) is unaffected — it isn't stored in this table."""
    removed = repo.delete_disabled_keys()
    return PurgeOut(removed=len(removed), ids=removed)


@router.delete("/{key_id}", status_code=204)
def delete_access_key(key_id: int) -> Response:
    """Hard-delete one key. Refused (409) unless the key is already disabled,
    so a live share link can't be dropped by a mis-click."""
    result = repo.delete_key(key_id)
    if result == "not_found":
        raise HTTPException(status_code=404, detail="Key not found.")
    if result == "active":
        raise HTTPException(status_code=409, detail="Disable the key before deleting it.")
    return Response(status_code=204)


@router.post("/{key_id}/extend", response_model=AccessKeyOut)
def extend_key_validity(key_id: int, body: ExtendInput) -> AccessKeyOut:
    row = repo.extend_validity(key_id, body.extendSeconds)
    if row is None:
        raise HTTPException(status_code=404, detail="Key not found.")
    return _to_out(row)


@router.get("/{key_id}/uses", response_model=list[UseOut])
def list_key_uses(key_id: int) -> list[UseOut]:
    return [UseOut(usedAt=str(r["used_at"])) for r in repo.list_uses(key_id)]
