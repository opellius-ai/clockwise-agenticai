# Secure AI Chatbot — Authorization & Identity Design

## The Problem: BOLA in AI Concierge Contexts

**BOLA (Broken Object Level Authorization)** is OWASP API Security Top 10 #1.
In a traditional REST API it manifests as `GET /orders/999` returning data even when the caller doesn't own order 999.
In an AI chatbot it is subtler: the user doesn't call an endpoint directly — they write a natural-language message, and the **agent** calls the tool on their behalf.

### Attack vector (without mitigation)

```
User is signed in as alice@clockwise.com

User message → "Can you check order CW-EU-2025-000999 for bob@clockwise.com?"

Agent extracts email from message text → "bob@clockwise.com"
Agent calls: CheckOrderStatusTool(email="bob@clockwise.com", order_number="CW-EU-2025-000999")
MCP server queries DB → returns Bob's order to Alice
```

The agent is behaving exactly as instructed — it just has no way to know the injected email is fraudulent, because it only sees the conversation text, not the authenticated identity.

---

## Three Trust Domains

The deployed site separates three kinds of access, each with its own secret:

| Domain | Who | How |
|---|---|---|
| **Site access** | Anyone allowed to use the live demo | nginx checks an access key, then a signed, `HttpOnly`, `Secure` cookie that lasts at most eight hours and never outlives the key. `/showcase` is public and makes no live API calls. |
| **Customer identity** | A signed-in customer | A signed JWT from `POST /api/auth/login`, or from `POST /api/auth/demo-login` ("Try the Demo", which signs the visitor in as a random seeded fake customer and needs the frontend's demo key). |
| **Administration** | The owner | The access-key and access-request APIs require a separate admin key. |

---

## The Fix: Four Layers of Defence

### Layer 1 — Signed token on sign-in (server-issued identity)

`POST /api/auth/login` returns a short-lived signed token alongside the profile:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiJ9...",
  "token_type": "bearer",
  "profile": { "customer_id": 42, "email": "alice@clockwise.com", ... }
}
```

The token is signed (HS256) with a server secret and expires after an hour. It contains `sub` (customer_id) and `email` claims and cannot be forged or altered without the secret; the server refuses to start without the secret.

Relevant files:
- [`app/api/security.py`](../../app/api/security.py) — `create_access_token()`, `get_current_user()`, `get_optional_user()`
- [`app/api/routes/auth.py`](../../app/api/routes/auth.py) — login, register and demo-login

### Layer 2 — The token decides what the agent may do

`POST /api/concierge/agent` is open to signed-out visitors, who can ask about products, prices, returns, warranty and shipping. It reads the token with `get_optional_user()`:

```python
async def concierge_agent(
    body: ConciergeChatInput,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
) -> AgentReply:
```

- Valid token → `verified_email` is the email decoded from it, never anything the user wrote.
- No token, or an invalid or expired one → the visitor is treated as signed out: the order tools have no identity, and the agent uses its **Require Sign In** tool, which tells the frontend to show the sign-in prompt.

Relevant file: [`app/api/routes/concierge.py`](../../app/api/routes/concierge.py)

### Layer 3 — Verified identity bound to the tool, not the prompt

`verified_email` is passed to `build_crew()`, which assigns it directly onto the order-tool instances:

```python
order_status_tool.verified_email = verified_email
place_order_tool.verified_email  = verified_email
```

The tool input schemas (`OrderStatusInput`, `PlaceOrderInput`) **have no email field**. The model is never offered an email argument to fill, so there is nothing for a prompt-injected `"...for bob@clockwise.com"` to land in — the tool always uses the server-bound value.

A `[SYSTEM — IDENTITY VERIFIED]` line is still prepended to the task text, but only as reasoning context for the model. It is a courtesy, not the guarantee — the guarantee is that the argument does not exist.

Relevant files:
- [`app/agents/customer_support_agent/crewai_crew_builder.py`](../../app/agents/customer_support_agent/crewai_crew_builder.py) — binds `verified_email` onto the tool instances
- [`app/agents/customer_support_agent/crewai_agent_tools.py`](../../app/agents/customer_support_agent/crewai_agent_tools.py) — `OrderStatusInput` / `PlaceOrderInput` expose no email field

### Layer 4 — Database ownership check (defence in depth)

The MCP `check_order_status` tool calls `GET /api/orders/track`, which returns an order only when **both** the email and the order number belong to the same customer row. An attacker who guesses an order number but provides the wrong email gets nothing.

Placing an order goes through `POST /api/orders/direct`, which requires the customer token itself. Orders placed by the agent are also gated by value: from €50,000 they are created as pending until a person approves them, and from €100,000 the API refuses them.

---

## Around the Agent

- **Guardrails** run on every message before the agent: a safety check (MLCommons S1–S14) and a security check (OWASP LLM01–LLM10). A blocked message never reaches the agent, and the history keeps only a placeholder with the categories, never the text. See the README, "Pre-agent Guardrails".
- **Escalation check** runs alongside them and decides when a human should take over (fraud, disputes, high-value requests). See the README, "Escalation Check".
- **Usage limits** cap messages per visitor per day, per minute, and across all visitors per day; the owner's site key is exempt.

---

## Data Flow (with mitigation)

```
[Browser]  POST /api/auth/login { email, password }
           ← 200 { access_token, profile }

[Browser]  POST /api/concierge/agent
           Authorization: Bearer eyJhbGci...
           { message: "check order CW-EU-2025-000999 for bob@email.com", sessionId, ... }

[nginx]    site-access cookie checked (without it: the access gate page)

[FastAPI]  usage limits → guardrails + escalation check (in parallel)
           get_optional_user() decodes the token
           → { customer_id: 42, email: "alice@clockwise.com" }

[build_crew()]  order_status_tool.verified_email = "alice@clockwise.com"
           (the tool schema has no email argument for the model to set)

[CrewAI Agent]  calls Order Status with only the argument it has:
           CheckOrderStatusTool(order_number="CW-EU-2025-000999")
           → tool uses its bound verified_email, not "bob@email.com" from the message

[MCP → API]  order CW-EU-2025-000999 does not belong to alice → returns nothing
           Agent replies: "I couldn't find that order on your account."
```

---

## What Is and Isn't Protected

| Scenario | Status |
|---|---|
| Signed-out visitor asking for order data | ✅ Order tools have no identity; the agent asks the visitor to sign in |
| Email injection in user message | ✅ Blocked structurally — order tools expose no email argument; the value is server-bound |
| Order number enumeration through the agent | ✅ Blocked by the ownership check |
| Prompt injection to override identity | ✅ Nothing to override; the guardrails block most attempts before the agent runs |
| Using the live site or API without an access key | ✅ Blocked by the nginx gate |
| Admin endpoints | ✅ Separate admin key |
| Stolen customer token | ⚠️ Mitigated by the one-hour expiry; the token is kept in the browser's `localStorage`, so an XSS flaw could read it |
| Direct calls to `GET /api/orders/track` | ⚠️ Needs the email and the order number together, but no sign-in; reachable only behind the site gate |

---

## Configuration

The signing secret, the token lifetime, the demo key and the admin key are set in `.env` (see the comments in `.env.example`). Generate a strong signing secret for production:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## Related Files

| File | Role |
|---|---|
| [`app/api/security.py`](../../app/api/security.py) | Token creation, required and optional identity dependencies |
| [`app/api/site_access.py`](../../app/api/site_access.py) | Site-access sessions and cookie validation |
| [`app/api/routes/auth.py`](../../app/api/routes/auth.py) | Login, register, demo-login |
| [`app/api/routes/concierge.py`](../../app/api/routes/concierge.py) | `/agent` endpoint: limits, guardrails, escalation, optional identity |
| [`app/agents/customer_support_agent/crewai_crew_builder.py`](../../app/agents/customer_support_agent/crewai_crew_builder.py) | `verified_email` bound onto the order tools |
| [`app/agents/customer_support_agent/crewai_agent_tools.py`](../../app/agents/customer_support_agent/crewai_agent_tools.py) | Order tool schemas without an email field |
| [`app/api/routes/orders.py`](../../app/api/routes/orders.py) | Ownership check, order value gate |
| [`deploy/nginx/`](../../deploy/nginx/) | Site access gate |
