"""
Sets one shared password, DEV_SEED_PASSWORD from .env, for the seeded customers.

    python scripts/seed_dev_passwords.py           customers without a password only (safe to re-run)
    python scripts/seed_dev_passwords.py --reset   also replace the password of the seeded (fake)
                                                   accounts, those on SHOWCASE_ACCOUNT_DOMAIN

Customers who registered with their own password are never changed. "Try the Demo" signs
visitors in without a password, so changing this one does not affect it.
The password is never printed.
"""
from __future__ import annotations

import argparse
import os
import sys

import bcrypt
import psycopg
from dotenv import load_dotenv


def _conn_params() -> dict:
    params: dict = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true",
                        help="also replace the password of the seeded accounts")
    args = parser.parse_args()
    load_dotenv()

    password = os.getenv("DEV_SEED_PASSWORD", "").strip()
    if len(password) < 12 or password.startswith("CHANGE_ME"):
        sys.exit("Set DEV_SEED_PASSWORD in .env (at least 12 characters) first.")
    domain = os.getenv("SHOWCASE_ACCOUNT_DOMAIN", "").strip().lower()
    if args.reset and not domain:
        sys.exit("--reset needs SHOWCASE_ACCOUNT_DOMAIN in .env, to touch only the seeded accounts.")

    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    with psycopg.connect(**_conn_params()) as conn:
        filled = conn.execute(
            "UPDATE clockwise.customers SET password_hash = %s WHERE password_hash IS NULL",
            (pw_hash,),
        ).rowcount
        reset = 0
        if args.reset:
            reset = conn.execute(
                "UPDATE clockwise.customers SET password_hash = %s "
                "WHERE lower(email) LIKE %s AND password_hash IS DISTINCT FROM %s",
                (pw_hash, f"%@{domain}", pw_hash),
            ).rowcount
        conn.commit()

    print(f"Password set for {filled} customer(s) without one.")
    if args.reset:
        print(f"Password replaced for {reset} seeded account(s) (@{domain}).")


if __name__ == "__main__":
    main()
