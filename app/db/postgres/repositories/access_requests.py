"""
Access-key request repository — backs the self-service "Don't have an
access key? Request one" flow on the public gate page.

A request starts pending, the admin gets notified (app/api/email.py), and
the admin approves (choosing a validity duration, which becomes the issued
key's expires_at — see access_keys.create_key) or rejects it from the
hidden admin page. Approving creates a real row in clockwise.access_keys
and emails it to the requestor.

Provisioned by scripts/setup_access_keys_table.py, same as access_keys.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import psycopg
from psycopg.rows import dict_row

_SELECT_COLUMNS = (
    "id, name, email, requested_at, status, reviewed_at, issued_key_id"
)


def _conn_params() -> dict[str, Any]:
    params: dict[str, Any] = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
        "row_factory": dict_row,
        "autocommit": True,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def create_request(name: Optional[str], email: str) -> dict:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"INSERT INTO clockwise.access_key_requests (name, email) VALUES (%s, %s) "
            f"RETURNING {_SELECT_COLUMNS}",
            (name, email),
        ).fetchone()


def list_requests() -> list[dict]:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"SELECT {_SELECT_COLUMNS} FROM clockwise.access_key_requests "
            f"ORDER BY (status = 'pending') DESC, requested_at DESC"
        ).fetchall()


def get_request(request_id: int) -> Optional[dict]:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"SELECT {_SELECT_COLUMNS} FROM clockwise.access_key_requests WHERE id = %s",
            (request_id,),
        ).fetchone()


def mark_approved(request_id: int, issued_key_id: int) -> Optional[dict]:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"UPDATE clockwise.access_key_requests "
            f"SET status = 'approved', reviewed_at = now(), issued_key_id = %s "
            f"WHERE id = %s AND status = 'pending' "
            f"RETURNING {_SELECT_COLUMNS}",
            (issued_key_id, request_id),
        ).fetchone()


def mark_rejected(request_id: int) -> Optional[dict]:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"UPDATE clockwise.access_key_requests "
            f"SET status = 'rejected', reviewed_at = now() "
            f"WHERE id = %s AND status = 'pending' "
            f"RETURNING {_SELECT_COLUMNS}",
            (request_id,),
        ).fetchone()
