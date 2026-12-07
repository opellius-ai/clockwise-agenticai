"""
Access-key repository — backs the admin-managed site-access keys.

These are additional, individually enable/disable-able keys layered on top
of the env-var SITE_ACCESS_API_KEY (see app/api/site_access.py), which keeps
working unconditionally as a bootstrap/master key — so disabling every
DB-backed key here can never lock the admin out of the site.

The clockwise.access_keys table itself is provisioned once via
scripts/setup_access_keys_table.py, not auto-created here: the app role
(POSTGRES_USER) has no CREATE privilege on the clockwise schema by design.

Usage counters (first_used_at, last_used_at, use_count) plus the full
per-redemption log in access_key_uses record redemptions — i.e. when a
visitor's ?access_key= actually gets checked against this table
(app/api/routes/access.py) — not every subsequent request a browser makes
with the resulting cookie, which would inflate the count to hundreds per visit.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import psycopg
from psycopg.rows import dict_row

_SELECT_COLUMNS = (
    "id, key_value, label, created_at, disabled, disabled_at, "
    "first_used_at, last_used_at, use_count, expires_at"
)


class DuplicateKeyValue(Exception):
    """create_key was given a key_value that already exists — violates the
    UNIQUE constraint on clockwise.access_keys.key_value. Only reachable when
    the admin supplies the value by hand; generated values don't collide."""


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


def list_keys() -> list[dict]:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"SELECT {_SELECT_COLUMNS} FROM clockwise.access_keys ORDER BY created_at DESC"
        ).fetchall()


def create_key(key_value: str, label: Optional[str], validity_seconds: Optional[int] = None) -> dict:
    """validity_seconds: None for a key that never expires (matches keys
    generated directly on the admin page); otherwise expires_at is computed
    server-side as now() + validity_seconds using the DB's own clock, rather
    than a precomputed Python timestamp, to avoid app/DB clock-skew issues.

    Raises DuplicateKeyValue if key_value is already taken."""
    with psycopg.connect(**_conn_params()) as conn:
        # %s::int cast — see extend_validity's comment: a bare `%s IS NULL`
        # left postgres unable to infer the parameter's type whenever a
        # never-expiring key (validity_seconds=None) was created, 500ing
        # every "No expiry" key generated from the admin page.
        try:
            return conn.execute(
                f"INSERT INTO clockwise.access_keys (key_value, label, expires_at) "
                f"VALUES (%s, %s, CASE WHEN %s::int IS NULL THEN NULL ELSE now() + make_interval(secs => %s::int) END) "
                f"RETURNING {_SELECT_COLUMNS}",
                (key_value, label, validity_seconds, validity_seconds),
            ).fetchone()
        except psycopg.errors.UniqueViolation as exc:
            raise DuplicateKeyValue(key_value) from exc


def set_disabled(key_id: int, disabled: bool) -> Optional[dict]:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            f"UPDATE clockwise.access_keys "
            f"SET disabled = %s, disabled_at = CASE WHEN %s THEN now() ELSE NULL END "
            f"WHERE id = %s "
            f"RETURNING {_SELECT_COLUMNS}",
            (disabled, disabled, key_id),
        ).fetchone()


def delete_key(key_id: int) -> str:
    """Hard-delete a single key. Refused unless the key is already disabled,
    so a live share link can never be destroyed by a mis-click. Returns
    'deleted', 'not_found', or 'active'.

    The key's access_key_uses log goes too (ON DELETE CASCADE); any
    access_key_requests that issued this key have issued_key_id nulled first,
    so the delete isn't blocked by that FK even on a database provisioned
    before the ON DELETE SET NULL migration in setup_access_keys_table.py."""
    with psycopg.connect(**_conn_params()) as conn:
        existing = conn.execute(
            "SELECT disabled FROM clockwise.access_keys WHERE id = %s", (key_id,)
        ).fetchone()
        if existing is None:
            return "not_found"
        if not existing["disabled"]:
            return "active"
        conn.execute(
            """
            WITH cleared AS (
                UPDATE clockwise.access_key_requests
                SET issued_key_id = NULL
                WHERE issued_key_id = %s
            )
            DELETE FROM clockwise.access_keys WHERE id = %s
            """,
            (key_id, key_id),
        )
        return "deleted"


def delete_disabled_keys() -> list[int]:
    """Hard-delete every disabled key in one statement — the admin page's
    'Purge disabled' action and scripts/purge_disabled_access_keys.py.
    Returns the ids removed, so the caller can report a count and drop those
    rows. See delete_key for the FK / cascade notes; the data-modifying CTE
    always runs, referenced or not (a Postgres guarantee)."""
    with psycopg.connect(**_conn_params()) as conn:
        rows = conn.execute(
            """
            WITH cleared AS (
                UPDATE clockwise.access_key_requests
                SET issued_key_id = NULL
                WHERE issued_key_id IN (
                    SELECT id FROM clockwise.access_keys WHERE disabled = true
                )
            )
            DELETE FROM clockwise.access_keys WHERE disabled = true
            RETURNING id
            """
        ).fetchall()
    return [r["id"] for r in rows]


def redeem_if_active(key_value: str) -> Optional[dict]:
    """Atomically check the key is active (not disabled, not expired), bump
    its counters, and log the redemption's timestamp — all in one statement
    (avoids a check-then-update race between concurrent requests, and keeps
    the use_count / access_key_uses log from ever drifting apart). Returns
    the key's identity, label, expiry and post-increment counters when valid
    (use_count == 1 means this was the first use), otherwise None — so the
    caller can cap the browser session to the key's expiry and notify on the
    redemption."""
    with psycopg.connect(**_conn_params()) as conn:
        row = conn.execute(
            """
            WITH updated AS (
                UPDATE clockwise.access_keys
                SET use_count = use_count + 1,
                    last_used_at = now(),
                    first_used_at = COALESCE(first_used_at, now())
                WHERE key_value = %s AND disabled = false
                AND (expires_at IS NULL OR expires_at > now())
                RETURNING id, label, expires_at, use_count, first_used_at, last_used_at
            ),
            logged AS (
                INSERT INTO clockwise.access_key_uses (access_key_id)
                SELECT id FROM updated
            )
            SELECT id, label, expires_at, use_count, first_used_at, last_used_at FROM updated
            """,
            (key_value,),
        ).fetchone()
    return row


def is_active(key_id: int) -> bool:
    """True if the key still exists, is not disabled, and is not expired —
    lets an already-issued browser session be revoked live (see
    verify_site_access_token in app/api/site_access.py) the moment its key is
    disabled or deleted, instead of only blocking future redemptions."""
    with psycopg.connect(**_conn_params()) as conn:
        row = conn.execute(
            "SELECT 1 FROM clockwise.access_keys WHERE id = %s AND disabled = false "
            "AND (expires_at IS NULL OR expires_at > now())",
            (key_id,),
        ).fetchone()
    return row is not None


def list_uses(key_id: int, limit: int = 500) -> list[dict]:
    """Every recorded redemption timestamp for one key, most recent first —
    the full log behind the admin page's first/last/count summary."""
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(
            "SELECT used_at FROM clockwise.access_key_uses "
            "WHERE access_key_id = %s ORDER BY used_at DESC LIMIT %s",
            (key_id, limit),
        ).fetchall()


def extend_validity(key_id: int, additional_seconds: Optional[int]) -> Optional[dict]:
    """Push a key's expiry out by additional_seconds, computed from whichever
    is later of its current expires_at or now() — so extending a key that's
    already far in the future adds on top of that, while extending one that
    has already lapsed (or never had an expiry checked) resets the clock from
    now rather than compounding onto a stale past date. additional_seconds of
    None clears expires_at entirely (the key never expires)."""
    with psycopg.connect(**_conn_params()) as conn:
        # %s::int casts are required here — with additional_seconds bound to
        # SQL NULL (the "clear expiry" case), postgres can't otherwise infer
        # the parameter's type from a bare `IS NULL` comparison and raises
        # IndeterminateDatatype before the CASE is even evaluated.
        return conn.execute(
            f"UPDATE clockwise.access_keys "
            f"SET expires_at = CASE WHEN %s::int IS NULL THEN NULL "
            f"    ELSE GREATEST(COALESCE(expires_at, now()), now()) + make_interval(secs => %s::int) END "
            f"WHERE id = %s "
            f"RETURNING {_SELECT_COLUMNS}",
            (additional_seconds, additional_seconds, key_id),
        ).fetchone()
