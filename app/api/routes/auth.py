"""
Auth routes — login and registration against clockwise.customers.

POST /api/auth/login       — validate email + password, return customer profile
POST /api/auth/register    — create new customer with their own password
                             (dev seed password is NOT applied to new accounts)
POST /api/auth/demo-login  — recruiter/showcase endpoint, logs in as a random
                             seeded customer (see docstring below)
"""

from __future__ import annotations

import logging
import os
import secrets
from typing import Any, Optional

import bcrypt
import psycopg
from fastapi import APIRouter, Header, HTTPException
from psycopg.rows import dict_row
from pydantic import BaseModel

from app.api.security import create_access_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

DEMO_LOGIN_API_KEY = os.getenv("DEMO_LOGIN_API_KEY", "")


def _conn_params() -> dict[str, Any]:
    params: dict[str, Any] = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
        "row_factory": dict_row,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


# ── Models ────────────────────────────────────────────────────────────────────

class LoginInput(BaseModel):
    email: str
    password: str


class RegisterInput(BaseModel):
    first_name: str
    last_name: str
    email: str
    password: str
    phone_number: Optional[str] = ""
    country: Optional[str] = ""
    city: Optional[str] = ""


class CustomerProfile(BaseModel):
    customer_id: int
    first_name: str
    last_name: str
    email: str
    phone_number: str
    country: str
    city: str
    postal_code: Optional[str]
    address_line_1: Optional[str]
    address_line_2: Optional[str]
    loyalty_tier: str
    preferred_language: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    profile: CustomerProfile


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/login", response_model=LoginResponse)
def login(body: LoginInput) -> LoginResponse:
    with psycopg.connect(**_conn_params()) as conn:
        row = conn.execute(
            """
            SELECT customer_id, first_name, last_name, email,
                   phone_number, country, city, postal_code,
                   address_line_1, address_line_2,
                   loyalty_tier, preferred_language, password_hash
            FROM clockwise.customers
            WHERE lower(email) = lower(%s)
            LIMIT 1
            """,
            (body.email,),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    pw_hash = row.get("password_hash")
    if not pw_hash:
        raise HTTPException(status_code=401, detail="No password set for this account")

    if not bcrypt.checkpw(body.password.encode(), pw_hash.encode()):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    profile = CustomerProfile(**{k: row[k] for k in CustomerProfile.model_fields if k in row})
    token   = create_access_token(customer_id=profile.customer_id, email=profile.email)
    return LoginResponse(access_token=token, profile=profile)


@router.post("/demo-login", response_model=LoginResponse)
def demo_login(x_demo_api_key: str = Header(alias="X-Demo-Api-Key")) -> LoginResponse:
    """
    Recruiter/portfolio showcase endpoint — logs in as one random seeded
    customer, no credentials required. Gated by a shared key rather than a
    real secret: DEMO_LOGIN_API_KEY is also embedded in the public frontend
    bundle (VITE_DEMO_API_KEY) to unlock a "Try the demo" button, so it only
    deters casual/automated hits — all seeded customers are synthetic data.
    """
    if not DEMO_LOGIN_API_KEY or not secrets.compare_digest(x_demo_api_key, DEMO_LOGIN_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing demo API key")

    with psycopg.connect(**_conn_params()) as conn:
        row = conn.execute(
            """
            SELECT customer_id, first_name, last_name, email,
                   phone_number, country, city, postal_code,
                   address_line_1, address_line_2,
                   loyalty_tier, preferred_language
            FROM clockwise.customers
            ORDER BY random()
            LIMIT 1
            """
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="No customers available for demo login")

    profile = CustomerProfile(**{k: row[k] for k in CustomerProfile.model_fields if k in row})
    token   = create_access_token(customer_id=profile.customer_id, email=profile.email)
    return LoginResponse(access_token=token, profile=profile)


@router.post("/register", response_model=LoginResponse, status_code=201)
def register(body: RegisterInput) -> LoginResponse:
    pw_hash = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()

    with psycopg.connect(**_conn_params()) as conn:
        existing = conn.execute(
            "SELECT 1 FROM clockwise.customers WHERE lower(email) = lower(%s) LIMIT 1",
            (body.email,),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists")

        row = conn.execute(
            """
            INSERT INTO clockwise.customers
                (first_name, last_name, email, phone_number, country, city,
                 postal_code, address_line_1, address_line_2,
                 preferred_language, loyalty_tier, password_hash)
            VALUES (%s, %s, %s, %s, %s, %s, '', '', '', 'en', 'standard', %s)
            RETURNING customer_id, first_name, last_name, email,
                      phone_number, country, city, postal_code,
                      address_line_1, address_line_2,
                      loyalty_tier, preferred_language
            """,
            (
                body.first_name, body.last_name, body.email,
                body.phone_number or "", body.country or "", body.city or "",
                pw_hash,
            ),
        ).fetchone()
        conn.commit()

    profile = CustomerProfile(**{k: row[k] for k in CustomerProfile.model_fields if k in row})
    token   = create_access_token(customer_id=profile.customer_id, email=profile.email)
    return LoginResponse(access_token=token, profile=profile)
