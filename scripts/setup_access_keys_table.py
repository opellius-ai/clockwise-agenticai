#!/usr/bin/env python3
"""
One-time provisioning for the admin-managed access-keys table (backs the
hidden /system/access-keys page). Run once per environment — the app role
(POSTGRES_USER) has no CREATE privilege on the clockwise schema by design
(see scripts/setup_database.py), so this table can't be auto-created lazily
at request time the way SQLite-style "create if missing" code usually would.

Usage:
    python scripts/setup_access_keys_table.py
"""

from __future__ import annotations

import getpass
import logging
import os
from pathlib import Path

import psycopg

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = REPO_ROOT / ".env"


def load_dotenv() -> None:
    if not ENV_FILE.exists():
        return
    with ENV_FILE.open() as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def admin_params() -> dict:
    default_admin = os.getenv("POSTGRES_ADMIN_USER") or getpass.getuser()
    params: dict = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": default_admin,
        "connect_timeout": 10,
        "autocommit": True,
    }
    pwd = os.getenv("POSTGRES_ADMIN_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def main() -> None:
    load_dotenv()
    db_user = os.getenv("POSTGRES_USER", "clockwise_app")

    logger.info("Connecting to PostgreSQL as admin...")
    with psycopg.connect(**admin_params()) as conn:
        logger.info("Creating clockwise.access_keys if missing...")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS clockwise.access_keys (
                id SERIAL PRIMARY KEY,
                key_value TEXT UNIQUE NOT NULL,
                label TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                disabled BOOLEAN NOT NULL DEFAULT false,
                disabled_at TIMESTAMPTZ
            )
            """
        )

        logger.info("Ensuring usage-tracking columns (idempotent)...")
        conn.execute(
            """
            ALTER TABLE clockwise.access_keys
                ADD COLUMN IF NOT EXISTS first_used_at TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS last_used_at TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS use_count INTEGER NOT NULL DEFAULT 0
            """
        )

        logger.info("Ensuring expires_at column (idempotent)...")
        conn.execute(
            """
            ALTER TABLE clockwise.access_keys
                ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ
            """
        )

        logger.info("Creating clockwise.access_key_uses if missing...")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS clockwise.access_key_uses (
                id SERIAL PRIMARY KEY,
                access_key_id INTEGER NOT NULL
                    REFERENCES clockwise.access_keys(id) ON DELETE CASCADE,
                used_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_access_key_uses_access_key_id
                ON clockwise.access_key_uses (access_key_id)
            """
        )

        logger.info("Creating clockwise.access_key_requests if missing...")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS clockwise.access_key_requests (
                id SERIAL PRIMARY KEY,
                name TEXT,
                email TEXT NOT NULL,
                requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                status TEXT NOT NULL DEFAULT 'pending',
                reviewed_at TIMESTAMPTZ,
                issued_key_id INTEGER REFERENCES clockwise.access_keys(id)
            )
            """
        )

        logger.info("Ensuring issued_key_id FK nulls out on key deletion (idempotent)...")
        # Plain FK (NO ACTION) would block hard-deleting a key that had been
        # issued via a request; the admin page's delete / purge actions and
        # scripts/purge_disabled_access_keys.py rely on this cascading to NULL.
        conn.execute(
            "ALTER TABLE clockwise.access_key_requests "
            "DROP CONSTRAINT IF EXISTS access_key_requests_issued_key_id_fkey"
        )
        conn.execute(
            "ALTER TABLE clockwise.access_key_requests "
            "ADD CONSTRAINT access_key_requests_issued_key_id_fkey "
            "FOREIGN KEY (issued_key_id) REFERENCES clockwise.access_keys(id) "
            "ON DELETE SET NULL"
        )

        logger.info("Granting table + sequence access to %r...", db_user)
        for table, seq in (
            ("access_keys", "access_keys_id_seq"),
            ("access_key_uses", "access_key_uses_id_seq"),
            ("access_key_requests", "access_key_requests_id_seq"),
        ):
            # DELETE is needed on access_keys for the delete/purge endpoints and
            # on access_key_uses for the ON DELETE CASCADE to fire under the app
            # role.
            conn.execute(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON clockwise.{table} "
                f"TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
            )
            conn.execute(
                f"GRANT USAGE, SELECT ON SEQUENCE clockwise.{seq} "
                f"TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
            )

    logger.info("Done.")


if __name__ == "__main__":
    main()
