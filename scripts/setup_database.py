#!/usr/bin/env python3
"""
Database setup script for the Clockwise eCommerce support system.

Creates the PostgreSQL database and user (if they don't exist), then runs
the schema-and-seed SQL from data/input/clockwise_schema_and_seed.sql.

Usage:
    python scripts/setup_database.py [--drop-first]

Environment variables (all read from .env or the shell):
    POSTGRES_HOST       default: localhost
    POSTGRES_PORT       default: 5432
    POSTGRES_DB         default: clockwise
    POSTGRES_USER       default: clockwise_app
    POSTGRES_PASSWORD   required for the app user
    POSTGRES_ADMIN_USER default: current OS user (must have CREATEDB / CREATEROLE)
                        On Homebrew/macOS installs the superuser is your login name,
                        not "postgres". Set this in .env if it differs.
    POSTGRES_ADMIN_PASSWORD  if unset, relies on peer auth or .pgpass
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

import psycopg
from psycopg import OperationalError

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = REPO_ROOT / "data" / "input" / "clockwise_schema_and_seed.sql"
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
    # Default to the OS username — Homebrew PostgreSQL on macOS creates the
    # superuser with the login name, not "postgres".
    default_admin = os.getenv("POSTGRES_ADMIN_USER") or getpass.getuser()
    params: dict = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": "postgres",
        "user": default_admin,
        "connect_timeout": 10,
        "autocommit": True,
    }
    pwd = os.getenv("POSTGRES_ADMIN_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def app_params(dbname: str | None = None) -> dict:
    params: dict = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": dbname or os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "clockwise_app"),
        "connect_timeout": 10,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def ensure_database_and_user(drop_first: bool) -> None:
    db_name = os.getenv("POSTGRES_DB", "clockwise")
    db_user = os.getenv("POSTGRES_USER", "clockwise_app")
    db_password = os.getenv("POSTGRES_PASSWORD", "")

    if not db_password:
        logger.warning(
            "POSTGRES_PASSWORD is not set — the app user will be created without a password."
        )

    logger.info("Connecting to PostgreSQL as admin...")
    with psycopg.connect(**admin_params()) as conn:
        if drop_first:
            logger.info("Dropping database %r if it exists...", db_name)
            conn.execute(
                f"DROP DATABASE IF EXISTS {psycopg.sql.Identifier(db_name).as_string(conn)}"
            )
            logger.info("Database dropped.")

        # Create role/user if missing.
        row = conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (db_user,)
        ).fetchone()
        if row is None:
            logger.info("Creating role %r...", db_user)
            if db_password:
                conn.execute(
                    f"CREATE ROLE {psycopg.sql.Identifier(db_user).as_string(conn)} "
                    f"LOGIN PASSWORD {psycopg.sql.Literal(db_password).as_string(conn)}"
                )
            else:
                conn.execute(
                    f"CREATE ROLE {psycopg.sql.Identifier(db_user).as_string(conn)} LOGIN"
                )
        else:
            logger.info("Role %r already exists.", db_user)
            if db_password:
                conn.execute(
                    f"ALTER ROLE {psycopg.sql.Identifier(db_user).as_string(conn)} "
                    f"PASSWORD {psycopg.sql.Literal(db_password).as_string(conn)}"
                )

        # Create database if missing.
        row = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
        ).fetchone()
        if row is None:
            logger.info("Creating database %r owned by %r...", db_name, db_user)
            conn.execute(
                f"CREATE DATABASE {psycopg.sql.Identifier(db_name).as_string(conn)} "
                f"OWNER {psycopg.sql.Identifier(db_user).as_string(conn)}"
            )
        else:
            logger.info("Database %r already exists.", db_name)
            conn.execute(
                f"ALTER DATABASE {psycopg.sql.Identifier(db_name).as_string(conn)} "
                f"OWNER TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
            )

        # Grant all privileges on the database to the app user.
        conn.execute(
            f"GRANT ALL PRIVILEGES ON DATABASE "
            f"{psycopg.sql.Identifier(db_name).as_string(conn)} "
            f"TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
        )
        logger.info("Privileges granted.")


def run_sql_file() -> None:
    if not SQL_PATH.exists():
        logger.error("SQL file not found: %s", SQL_PATH)
        sys.exit(1)

    sql_content = SQL_PATH.read_text(encoding="utf-8")
    db_name = os.getenv("POSTGRES_DB", "clockwise")

    logger.info("Running SQL from %s on database %r...", SQL_PATH, db_name)

    # Connect as admin to the target DB so the schema can be created with full permissions.
    params = admin_params()
    params["dbname"] = db_name
    params.pop("autocommit", None)

    with psycopg.connect(**params, autocommit=False) as conn:
        try:
            conn.execute(sql_content)
            conn.commit()
            logger.info("Schema and seed data applied successfully.")
        except Exception as exc:
            conn.rollback()
            logger.error("SQL execution failed: %s", exc)
            raise

    # Grant schema + table access to the app user.
    db_user = os.getenv("POSTGRES_USER", "clockwise_app")
    params2 = admin_params()
    params2["dbname"] = db_name
    with psycopg.connect(**params2) as conn:
        conn.execute(
            f"GRANT USAGE ON SCHEMA clockwise TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
        )
        conn.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA clockwise "
            f"TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
        )
        conn.execute(
            f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA clockwise "
            f"TO {psycopg.sql.Identifier(db_user).as_string(conn)}"
        )
        conn.commit()
        logger.info("Schema permissions granted to %r.", db_user)


def verify_data() -> None:
    logger.info("Verifying seeded data...")
    params = app_params()
    try:
        with psycopg.connect(**params) as conn:
            products = conn.execute(
                "SELECT COUNT(*) FROM clockwise.products"
            ).fetchone()[0]
            customers = conn.execute(
                "SELECT COUNT(*) FROM clockwise.customers"
            ).fetchone()[0]
            orders = conn.execute(
                "SELECT COUNT(*) FROM clockwise.orders"
            ).fetchone()[0]
        logger.info(
            "Verification passed — products: %d, customers: %d, orders: %d",
            products, customers, orders,
        )
    except OperationalError as exc:
        logger.error("Could not connect as app user to verify data: %s", exc)
        logger.info(
            "The schema was applied. Check POSTGRES_USER / POSTGRES_PASSWORD if verification fails."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Set up the Clockwise PostgreSQL database.")
    parser.add_argument(
        "--drop-first",
        action="store_true",
        help="Drop the database before recreating it (destructive — loses all data).",
    )
    args = parser.parse_args()

    load_dotenv()

    try:
        ensure_database_and_user(drop_first=args.drop_first)
        run_sql_file()
        verify_data()
        logger.info("Database setup complete.")
    except OperationalError as exc:
        logger.error("Could not connect to PostgreSQL: %s", exc)
        logger.error(
            "Make sure PostgreSQL is running and POSTGRES_ADMIN_USER / "
            "POSTGRES_ADMIN_PASSWORD are correct."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
