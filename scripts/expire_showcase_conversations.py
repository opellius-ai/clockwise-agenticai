"""
One-off: apply the 24-hour conversation lifetime (app/memory/redis_upstash/retention.py) to the
conversations stored before it existed, with 90-day (history) and 30-day (summary, index) lifetimes.

Redis does not record when a key was written, but each conversation write reset its expiry to the
full lifetime, so  idle time = full lifetime - time left.  Per key:
  chat:{id}                      history: idle >= 24 h -> deleted; else expires 24 h after its last message
  chat:{id}:summary              follows its history (deleted with it, else the same expiry)
  user:{session}:conversations   conversation index: same rule, from its 30-day lifetime
  escalation_case:{id}           same rule, from the history's lifetime

Conversations are not linked to an account in Redis, so the script only runs while every customer
in the database is a fake account (SHOWCASE_ACCOUNT_DOMAIN); otherwise it stops.

  .venv/bin/python scripts/expire_showcase_conversations.py            # preview, changes nothing
  .venv/bin/python scripts/expire_showcase_conversations.py --apply
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from upstash_redis import Redis  # noqa: E402

from app.db.postgres.repositories import support_queries as sq  # noqa: E402
from app.memory.redis_upstash import retention  # noqa: E402


def _int(name: str, default: int) -> int:
    try:
        return int((os.getenv(name) or str(default)).split("#")[0].strip())
    except ValueError:
        return default


HISTORY_TTL = _int("REDIS_CHAT_HISTORY_TTL_SECONDS", 7776000)
SESSION_TTL = _int("REDIS_SESSION_TTL_SECONDS", 2592000)
KEEP = retention.conversation_ttl(None)   # 24 hours


def scan(r: Redis, pattern: str) -> list[str]:
    cursor, keys = 0, []
    while True:
        cursor, batch = r.scan(cursor, match=pattern, count=1000)
        keys += batch
        if int(cursor) == 0:
            return keys


def real_accounts() -> int:
    domain = (os.getenv("SHOWCASE_ACCOUNT_DOMAIN") or "example-clockwise.eu").split("#")[0].strip().lstrip("@")
    with sq.get_connection() as conn, conn.cursor() as cur:
        cur.execute("select count(*) as n from clockwise.customers where lower(email) not like %s",
                    ("%@" + domain.lower(),))
        return int(cur.fetchone()["n"])


def plan(ttl_left: int, full: int) -> tuple[str, int]:
    """('delete' | 'expire' | 'keep', new ttl) for a key with ttl_left seconds left out of `full`."""
    if ttl_left < 0:            # -1: no expiry, -2: gone
        return ("expire", KEEP) if ttl_left == -1 else ("keep", 0)
    if ttl_left <= KEEP:        # already on the short lifetime (a re-run, or written by the new code)
        return "keep", 0
    idle = max(0, full - ttl_left)
    if idle >= KEEP:
        return "delete", 0
    left = KEEP - idle
    return ("expire", left) if left < ttl_left else ("keep", 0)


def main() -> None:
    apply = "--apply" in sys.argv
    n_real = real_accounts()
    if n_real:
        sys.exit(f"{n_real} customer(s) are not fake accounts; their conversations can't be told apart. Stopping.")
    r = Redis(url=os.getenv("UPSTASH_REDIS_REST_URL"), token=os.getenv("UPSTASH_REDIS_REST_TOKEN"))
    counts: Counter = Counter()
    deleted_histories: set[str] = set()
    history_ttl: dict[str, int] = {}

    chats = scan(r, "chat:*")
    histories = [k for k in chats if not k.endswith(":summary")]
    summaries = [k for k in chats if k.endswith(":summary")]
    for key in histories:
        action, ttl = plan(r.ttl(key), HISTORY_TTL)
        counts[f"history {action}"] += 1
        if action == "delete":
            deleted_histories.add(key)
        elif action == "expire":
            history_ttl[key] = ttl
        if apply and action == "delete":
            r.delete(key)
        elif apply and action == "expire":
            r.expire(key, ttl)
    for key in summaries:
        base = key[: -len(":summary")]
        if base in deleted_histories or base not in histories:
            action = "delete"
        elif base in history_ttl:
            action = "expire"
        else:   # its history is already on the short lifetime: same rule for the summary
            action, _ = plan(r.ttl(key), SESSION_TTL)
            if action == "expire":
                history_ttl[base] = KEEP
        counts[f"summary {action}"] += 1
        if apply and action == "delete":
            r.delete(key)
        elif apply and action == "expire":
            r.expire(key, history_ttl[base])
    for pattern, full, label in (("user:*:conversations", SESSION_TTL, "index"),
                                 ("escalation_case:*", HISTORY_TTL, "case")):
        for key in scan(r, pattern):
            action, ttl = plan(r.ttl(key), full)
            counts[f"{label} {action}"] += 1
            if apply and action == "delete":
                r.delete(key)
            elif apply and action == "expire":
                r.expire(key, ttl)

    print(("Applied" if apply else "Preview (nothing changed; --apply to apply)") + f": lifetime {KEEP} s")
    for k in sorted(counts):
        print(f"  {k}: {counts[k]}")


if __name__ == "__main__":
    main()
