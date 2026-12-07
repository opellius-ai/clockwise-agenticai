"""
JWT utilities for Clockwise API authentication.

Issue:  create_access_token(customer_id, email) → signed JWT
Verify: get_current_user(token) → {"customer_id": int, "email": str}

The token is short-lived (AUTH_TOKEN_TTL_MINUTES) and signed with JWT_SECRET_KEY.
Both values must be set in .env — the app refuses to start if JWT_SECRET_KEY is empty.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_SECRET     = os.getenv("JWT_SECRET_KEY", "")
_ALGORITHM  = "HS256"
_TTL_MINUTES = int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "60"))

_bearer = HTTPBearer(auto_error=True)
_optional_bearer = HTTPBearer(auto_error=False)


def _require_secret() -> None:
    if not _SECRET:
        raise RuntimeError(
            "JWT_SECRET_KEY is not set. Add it to .env before starting the server."
        )


def create_access_token(customer_id: int, email: str) -> str:
    _require_secret()
    payload = {
        "sub":  str(customer_id),
        "email": email,
        "exp":  datetime.now(timezone.utc) + timedelta(minutes=_TTL_MINUTES),
    }
    return jwt.encode(payload, _SECRET, algorithm=_ALGORITHM)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> dict:
    """
    FastAPI dependency — validates Bearer JWT and returns the verified identity.
    Raises 401 on missing/invalid/expired token.
    Usage:
        @router.post("/agent")
        async def endpoint(user: Annotated[dict, Depends(get_current_user)]):
            verified_email = user["email"]
    """
    _require_secret()
    try:
        payload = jwt.decode(
            credentials.credentials, _SECRET, algorithms=[_ALGORITHM]
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired — please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    email = payload.get("email")
    customer_id = payload.get("sub")
    if not email or not customer_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is missing required claims.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {"customer_id": int(customer_id), "email": email}


def get_optional_user(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_optional_bearer)],
) -> Optional[dict]:
    """
    Like get_current_user but returns None instead of 401 when no token is provided.
    Used by endpoints that are open to anonymous visitors but offer extra features
    (e.g. order lookup) when the caller is authenticated.
    """
    if credentials is None:
        return None
    _require_secret()
    try:
        payload = jwt.decode(
            credentials.credentials, _SECRET, algorithms=[_ALGORITHM]
        )
        email = payload.get("email")
        customer_id = payload.get("sub")
        if not email or not customer_id:
            return None
        return {"customer_id": int(customer_id), "email": email}
    except jwt.InvalidTokenError:
        return None
