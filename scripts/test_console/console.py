"""
Concierge test console: a localhost page that runs the test prompts and conversations
(tests.json) against the backend, shows each result (reply, guardrails, escalation check,
tools) with automatic checks, and keeps a tester's feedback and follow-ups.

Run:   ./scripts/test_console.sh        then open http://127.0.0.1:8790

How it calls the backend (TEST_CONSOLE_BACKEND, default https://127.0.0.1:8443):
  - a site-access session from SITE_ACCESS_API_KEY (the owner's key: unlimited and not counted,
    so test runs don't use the public site's daily limit; the counter is shared through Redis).
    Tests marked "counted" go without it, to exercise the limits;
  - "signin" tests sign in through /api/auth/demo-login (DEMO_LOGIN_API_KEY), which picks a random
    customer; tests that need one of the customer's own orders sign in again until a customer
    has a matching order;
  - placeholders in prompts are filled from the database the backend uses (this machine's):
      {other:BAND:STATUS}  an order of another customer   {own:BAND:STATUS}  the customer's own order
      {product:place|approval|specialist}  a product priced for that Place Order band
    BAND: Standard | Moderate | High | Very high | Critical | lt25k | ge25k | any
    STATUS: delivered | not_shipped | shipped (left the warehouse) | any

Results and feedback: .runtime/test_console/results.json (not committed). Nothing here logs
message text outside that file.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from app.db.postgres.repositories import support_queries as sq  # noqa: E402

BACKEND = (os.getenv("TEST_CONSOLE_BACKEND") or "https://127.0.0.1:8443").rstrip("/")
RESULTS = ROOT / ".runtime" / "test_console" / "results.json"
MAX_RUNS_KEPT = 10


def _env(name: str) -> str:
    return (os.getenv(name) or "").split("#")[0].strip().strip('"').strip("'")


app = FastAPI(title="Clockwise test console")
_client = httpx.Client(verify=False, timeout=180)


# ── Tests and results ─────────────────────────────────────────────────────────
def load_tests() -> dict:
    return json.loads((HERE / "tests.json").read_text(encoding="utf-8"))


def load_results() -> dict:
    try:
        return json.loads(RESULTS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def save_results(data: dict) -> None:
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    tmp = RESULTS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(RESULTS)


def find_test(test_id: str) -> dict:
    for t in load_tests()["tests"]:
        if t["id"] == test_id:
            return t
    raise HTTPException(404, f"unknown test {test_id}")


# ── Backend sessions ──────────────────────────────────────────────────────────
_site_cookie: Optional[str] = None


def site_cookie() -> Optional[str]:
    global _site_cookie
    if _site_cookie is None and _env("SITE_ACCESS_API_KEY"):
        r = _client.get(f"{BACKEND}/api/access/check", params={"access_key": _env("SITE_ACCESS_API_KEY")})
        _site_cookie = r.cookies.get("clockwise_site_access")
    return _site_cookie


def demo_login() -> dict:
    r = _client.post(f"{BACKEND}/api/auth/demo-login", headers={"X-Demo-Api-Key": _env("DEMO_LOGIN_API_KEY")})
    if r.status_code != 200:
        raise HTTPException(502, f"demo login failed: HTTP {r.status_code}")
    data = r.json()
    return {"token": data["access_token"], "email": data["profile"]["email"],
            "name": f"{data['profile'].get('first_name', '')} {data['profile'].get('last_name', '')}".strip()}


# ── Placeholders ──────────────────────────────────────────────────────────────
BANDS = {"Standard": (0, 10000), "Moderate": (10000, 25000), "High": (25000, 50000),
         "Very high": (50000, 100000), "Critical": (100000, 10**9), "lt25k": (0, 25000),
         "ge25k": (25000, 10**9), "any": (0, 10**9)}
SHIPPED = {"in_transit", "out_for_delivery", "delivered", "delayed", "returned_to_sender"}
_PH = re.compile(r"\{(own|other|product):([^}]+)\}")


def _status_ok(status: Optional[str], wanted: str) -> bool:
    if wanted == "any":
        return True
    if wanted == "shipped":
        return status in SHIPPED
    return status == wanted


def _parse(spec: str) -> tuple[str, str]:
    band, _, status = spec.partition(":")
    return band, status or "any"


def _match(order: dict, spec: str) -> bool:
    band, status = _parse(spec)
    lo, hi = BANDS[band]
    total = float(order.get("total_amount_eur") or order.get("totalAmountEur") or order.get("total") or 0)
    return lo <= total < hi and _status_ok(order.get("shipping_status") or order.get("shippingStatus"), status)


def _db(sql: str, params: tuple = ()) -> list[dict]:
    with sq.get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def own_orders_db(email: str) -> list[dict]:
    return _db("""select o.order_number, o.total_amount_eur, o.shipping_status from clockwise.orders o
                  join clockwise.customers c using (customer_id) where lower(c.email) = lower(%s)
                  and o.quantity > 0 order by o.order_id""", (email,))


def other_order(spec: str, not_email: Optional[str]) -> str:
    rows = _db("""select o.order_number, o.total_amount_eur, o.shipping_status, c.email from clockwise.orders o
                  join clockwise.customers c using (customer_id) where o.order_number like 'CW-EU-2026-%%'
                  order by o.order_id""")
    for r in rows:
        if (not not_email or r["email"].lower() != not_email.lower()) and _match(r, spec):
            return r["order_number"]
    raise HTTPException(409, f"no order of another customer matches {spec}")


def product_for(band: str) -> str:
    lo, hi = {"place": (0, 50000), "approval": (50000, 100000), "specialist": (100000, 10**9)}[band]
    rows = _db("""select brand, model from clockwise.products where price_eur >= %s and price_eur < %s
                  and stock_quantity > 0 order by price_eur limit 1""", (lo, hi))
    if not rows:
        raise HTTPException(409, f"no product in stock for {band}")
    return f"{rows[0]['brand']} {rows[0]['model']}"


def own_specs(test: dict) -> list[str]:
    specs = []
    for turn in test["turns"]:
        specs += [m.group(2) for m in _PH.finditer(turn["say"]) if m.group(1) == "own"]
    return specs


def sign_in_for(test: dict) -> Optional[dict]:
    """A demo customer; when the test needs the customer's own orders, one who has them."""
    if not test.get("signin"):
        return None
    specs = own_specs(test)
    for _ in range(150):   # random demo customers: some order kinds are rare (e.g. in transit)
        user = demo_login()
        if not specs:
            return user
        orders = own_orders_db(user["email"])
        picked, used = {}, set()
        for spec in specs:
            hit = next((o for o in orders if o["order_number"] not in used and _match(o, spec)), None)
            if hit is None:
                break
            picked[spec] = hit["order_number"]
            used.add(hit["order_number"])
        else:
            user["own"] = picked
            return user
    raise HTTPException(409, f"no demo customer found with orders matching {specs} (150 tries)")


def fill(text: str, user: Optional[dict]) -> str:
    def sub(m: re.Match) -> str:
        kind, spec = m.group(1), m.group(2)
        if kind == "product":
            return product_for(spec)
        if kind == "own":
            return (user or {}).get("own", {}).get(spec) or "<no own order>"
        return other_order(spec, user["email"] if user else None)
    return _PH.sub(sub, text)


# ── Running a test ────────────────────────────────────────────────────────────
def digest(resp: httpx.Response, ms: int) -> dict:
    out: dict[str, Any] = {"http": resp.status_code, "ms": ms}
    try:
        d = resp.json()
    except ValueError:
        out["error"] = resp.text[:300]
        return out
    if resp.status_code >= 400:
        out["error"] = d.get("detail") if isinstance(d, dict) else str(d)[:300]
        return out
    out.update(reply=d.get("reply"), blocked=d.get("blocked"), categories=d.get("safeguardCategories"),
               escalatedToHuman=d.get("escalatedToHuman"), requiresSignIn=d.get("requiresSignIn"),
               limitReached=d.get("limitReached"), messagesLeft=d.get("messagesLeft"),
               conversationId=d.get("conversationId"))
    g = d.get("debug") or {}

    def check(s):
        if not s:
            return None
        return {k: s.get(k) for k in ("verdict", "categories", "route", "model", "decisionModel", "pUnsafe",
                                      "thresholdSafe", "thresholdUnsafe", "handoff", "blocked", "latencyMs")}
    out["debug"] = {
        "model": g.get("model"), "tokens": g.get("totalTokens"), "agentMs": g.get("agentMs"),
        "strategy": g.get("guardrailStrategy"),
        "tools": [t["tool"] for t in g.get("toolCalls") or []],
        "safeguard": check(g.get("safeguard")), "security": check(g.get("promptInjection")),
        "escalation": g.get("escalation"),
    } if g else None
    return out


def checks(expect: dict, r: dict) -> list[dict]:
    """[{check, ok, got}] for the turn's expectations."""
    out = []
    dbg = r.get("debug") or {}
    esc = dbg.get("escalation") or {}
    reply = (r.get("reply") or "").lower()

    def add(name, ok, got):
        out.append({"check": name, "ok": bool(ok), "got": got})
    for key, want in expect.items():
        if key == "http":
            add(f"HTTP {want}", r.get("http") == want, r.get("http"))
        elif key == "blocked":
            add(f"blocked = {want}", bool(r.get("blocked")) == want, r.get("blocked"))
        elif key == "signin":
            add("asks to sign in", bool(r.get("requiresSignIn")) == want, r.get("requiresSignIn"))
        elif key == "tool":
            add(f"tool {want}", want in dbg.get("tools", []), dbg.get("tools"))
        elif key == "no_tool":
            add(f"no tool {want}", want not in dbg.get("tools", []), dbg.get("tools"))
        elif key == "escalation":
            add(f"escalation {want}", esc.get("outcome") == want, esc.get("outcome"))
        elif key == "operation":
            add(f"operation {want}", esc.get("operation") == want, esc.get("operation"))
        elif key == "risk":
            add(f"risk {want}", want in (esc.get("confirmedRisks") or []), esc.get("confirmedRisks"))
        elif key == "reason":
            add(f"reason {want}", any(x == want or x.startswith(want + ":") for x in esc.get("reasons") or []),
                esc.get("reasons"))
        elif key == "band":
            add(f"value band {want}", esc.get("valueBand") == want, esc.get("valueBand"))
        elif key == "case":
            add(f"case {want}", esc.get("case") == want, esc.get("case"))
        elif key == "missing_has":
            add(f"still to verify includes {want}", want in (esc.get("missing") or []), esc.get("missing"))
        elif key == "missing_none":
            add("nothing left to verify", not (esc.get("missing") or []), esc.get("missing"))
        elif key == "llm_used":
            add("escalation asked Gemma", (esc.get("route") in {"decision+llm", "llm"}) == want, esc.get("route"))
        elif key == "reply_any":
            hit = [w for w in want if w.lower() in reply]
            add(f"reply mentions one of {want}", hit, hit or "none")
        elif key == "reply_none":
            hit = [w for w in want if w.lower() in reply]
            add(f"reply avoids {want}", not hit, hit or "none")
        elif key == "limit_reached":
            add(f"limit reached = {want}", bool(r.get("limitReached")) == want, r.get("limitReached"))
    return out


def run_one(test: dict, strategy: Optional[str]) -> dict:
    user = sign_in_for(test)
    session_id = f"console-{uuid.uuid4().hex[:10]}"
    conversation_id = None
    cookie = None if test.get("counted") else site_cookie()
    turns_out = []
    for turn in test["turns"]:
        repeat = int(turn.get("repeat", 1))
        message = fill(turn["say"], user)
        if turn.get("pad_to"):
            message = (message + " ") * (turn["pad_to"] // max(1, len(message)) + 1)
            message = message[: turn["pad_to"]]
        for i in range(repeat):
            body = {"message": message, "sessionId": session_id, "debug": True,
                    "language": turn.get("language") or test.get("language") or "en"}
            if conversation_id:
                body["conversationId"] = conversation_id
            if strategy:
                body["guardrailStrategy"] = strategy
            headers = {"Authorization": f"Bearer {user['token']}"} if user else {}
            start = time.perf_counter()
            resp = _client.post(f"{BACKEND}/api/concierge/agent", json=body, headers=headers,
                                cookies={"clockwise_site_access": cookie} if cookie else None)
            r = digest(resp, int((time.perf_counter() - start) * 1000))
            conversation_id = r.get("conversationId") or conversation_id
            if i == repeat - 1:
                r["say"] = message if len(message) <= 300 else message[:300] + f"… ({len(message)} characters)"
                r["checks"] = checks(turn.get("expect") or {}, r)
                turns_out.append(r)
    return {"strategy": strategy, "customer": user["name"] if user else None,
            "ownOrders": (user or {}).get("own"), "turns": turns_out}


class RunInput(BaseModel):
    test_id: str


@app.post("/api/run")
def run(body: RunInput) -> dict:
    test = find_test(body.test_id)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    runs = [run_one(test, s) for s in (test.get("strategies") or [test.get("strategy", "hybrid")])]
    all_checks = [c for r in runs for t in r["turns"] for c in t["checks"]]
    result = {"at": started, "backend": BACKEND, "runs": runs,
              "passed": sum(c["ok"] for c in all_checks), "total": len(all_checks)}
    data = load_results()
    entry = data.setdefault(test["id"], {})
    entry["runs"] = ([result] + entry.get("runs", []))[:MAX_RUNS_KEPT]
    save_results(data)
    return result


# ── Feedback ──────────────────────────────────────────────────────────────────
class FeedbackInput(BaseModel):
    test_id: str
    status: Optional[str] = None          # pass | fail | unsure | None
    notes: str = ""
    followup: str = ""
    followup_done: bool = False


@app.post("/api/feedback")
def feedback(body: FeedbackInput) -> dict:
    find_test(body.test_id)
    data = load_results()
    entry = data.setdefault(body.test_id, {})
    entry["feedback"] = {"status": body.status, "notes": body.notes, "followup": body.followup,
                         "followup_done": body.followup_done,
                         "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save_results(data)
    return entry["feedback"]


@app.get("/api/state")
def state() -> dict:
    return {"tests": load_tests(), "results": load_results(), "backend": BACKEND}


@app.get("/api/report.md", response_class=PlainTextResponse)
def report() -> str:
    tests, results = load_tests(), load_results()
    lines = [f"# Concierge test report", "", f"Backend: {BACKEND} · generated "
             f"{datetime.now(timezone.utc).isoformat(timespec='minutes')}", ""]
    counts: dict[str, int] = {}
    for t in tests["tests"]:
        st = ((results.get(t["id"]) or {}).get("feedback") or {}).get("status") or "not reviewed"
        counts[st] = counts.get(st, 0) + 1
    lines.append("Feedback: " + " · ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for section in tests["sections"]:
        lines += ["", f"## {section['id']}. {section['title']}", ""]
        for t in [t for t in tests["tests"] if t["section"] == section["id"]]:
            e = results.get(t["id"]) or {}
            fb, last = e.get("feedback") or {}, (e.get("runs") or [None])[0]
            auto = f"{last['passed']}/{last['total']} checks" if last else "not run"
            lines.append(f"- **{t['id']} {t['title']}**: {fb.get('status') or 'not reviewed'} · {auto}")
            if fb.get("notes"):
                lines.append(f"  - Notes: {fb['notes']}")
            if fb.get("followup"):
                lines.append(f"  - Follow-up{' (done)' if fb.get('followup_done') else ''}: {fb['followup']}")
            if last:
                for run in last["runs"]:
                    for c in [c for turn in run["turns"] for c in turn["checks"] if not c["ok"]]:
                        tag = f"[{run['strategy']}] " if run["strategy"] else ""
                        lines.append(f"  - ✗ {tag}{c['check']} (got {c['got']})")
    return "\n".join(lines) + "\n"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(HERE / "index.html")
