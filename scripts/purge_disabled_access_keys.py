#!/usr/bin/env python3
"""
One-time cleanup: hard-delete every disabled key from clockwise.access_keys.

The hidden admin page (/system/access-keys) disables a key to revoke it; this
removes the disabled rows entirely — along with their access_key_uses log
(ON DELETE CASCADE) — and nulls issued_key_id on any access_key_requests that
had issued them, so the delete isn't blocked by that FK regardless of whether
scripts/setup_access_keys_table.py has been re-run with the ON DELETE SET NULL
change.

The env-var master key (SITE_ACCESS_API_KEY) is not in this table and is
unaffected. Connects as the Postgres admin role, like setup_access_keys_table.py.

Usage:
    python scripts/purge_disabled_access_keys.py
"""

from __future__ import annotations

import getpass
import logging
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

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
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def admin_params() -> dict:
    params: dict = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_ADMIN_USER") or getpass.getuser(),
        "connect_timeout": 10,
        "autocommit": True,
        "row_factory": dict_row,
    }
    pwd = os.getenv("POSTGRES_ADMIN_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def main() -> None:
    load_dotenv()

    with psycopg.connect(**admin_params()) as conn:
        disabled = conn.execute(
            "SELECT id, label, disabled_at FROM clockwise.access_keys "
            "WHERE disabled = true ORDER BY disabled_at"
        ).fetchall()

        if not disabled:
            logger.info("No disabled keys — nothing to remove.")
            return

        logger.info("Removing %d disabled key(s):", len(disabled))
        for row in disabled:
            logger.info(
                "  #%s  %s  (disabled %s)",
                row["id"],
                row["label"] or "(no label)",
                row["disabled_at"],
            )

        removed = conn.execute(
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

    logger.info("Done — removed %d disabled key(s).", len(removed))


if __name__ == "__main__":
    main()
