# Clockwise - an eCommerce AI Concierge

![The Clockwise storefront with the concierge widget open](doc/clockwise-concierge.webp)

A production-grade agentic AI customer-support and sales concierge for a fictional European luxury watch retailer. It combines structured catalogue and order tools, Pinecone RAG, persistent Redis memory, multilingual responses, vision-enriched product search, hybrid guardrails (decision models with an LLM for uncertain cases), a human-in-the-loop escalation check, and LangSmith evaluation. A bilingual portfolio case study is public at `/showcase`; the live storefront and APIs remain access-controlled.

Every setting (providers, models, keys, thresholds, lifetimes) lives in `.env`, created from the commented template `.env.example`.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI (HTTPS, port 8443) |
| Frontend | React / Vite (HTTPS, port 5190) |
| Agent Orchestration | CrewAI |
| Tool Protocol | FastMCP (stdio transport) |
| Vector Store | Pinecone (index, namespace, cloud and region set in `.env`) |
| Database | PostgreSQL (`clockwise` schema) |
| Memory | Upstash Redis |
| LLMs | Open-weight models through Ollama for the agent, RAG, summarization and vision, each with backups |
| Guardrails | Hybrid: a decision model scores harmful content (MLCommons S1–S14) and attacks (OWASP LLM01–LLM10); an LLM decides when it is unsure |
| Escalation (HITL) | A decision model judges the request type and risk cases; `app/escalation/hitl_policy.json` applies value bands and the operation × value matrix |
| Evaluation | LangSmith, with an LLM judge |

---

## Architecture Overview

```
Customer (browser)
    │
    ├─► /showcase ───────────────► Public React case study (no live API calls)
    │
    └─► storefront + /api/* ─────► nginx access gate
                                      │ access key → signed cookie (≤ 8 hours)
                                      ▼
Frontend (React — port 5190, HTTPS)
    │  Customer JWT is optional; required only for account/order operations
    ▼
FastAPI backend (port 8443, HTTPS)
    │
    ├─► /api/concierge/agent ─► usage limits → in parallel: guardrails (safeguard + security)
    │                       │                    and escalation check (decision model + HITL policy)
    │                       │   blocked → refusal, agent not run, placeholder kept in history
    │                       ▼
    │                     CrewAI Concierge Agent   (one agent, 10 tools, max_iter=5)
    │                       │
    │                       ├─► Brand Model Search ────► FastMCP → API → PostgreSQL
    │                       ├─► Product Search ────────► PostgreSQL (direct)
    │                       ├─► Product Details ───────► FastMCP → API → PostgreSQL
    │                       ├─► Price Range Search ────► FastMCP → API → PostgreSQL
    │                       ├─► Best Sellers ──────────► FastMCP → API → PostgreSQL
    │                       ├─► Appearance Search ─────► FastMCP → API → PostgreSQL
    │                       ├─► Order Status ──────────► FastMCP → API → PostgreSQL   (JWT)
    │                       ├─► Place Order ───────────► FastMCP → API → PostgreSQL   (JWT)
    │                       ├─► Require Sign In ───────► response flag only
    │                       └─► Policy Knowledge Base ─► Pinecone + RAG LLM
    │                    (older history compressed out-of-band by a separate summarization LLM)
    │
    ├─► /api/concierge/chat ──► RAG comparison: runs Simple, HyDE and Multi-Query RAG in parallel and returns
    │                         all three answers (the site does not call it; the concierge uses Simple RAG)
    ├─► /api/auth   ──► JWT login / register
    ├─► /api/orders ──► Order history (JWT-protected)
    ├─► /api/sessions ► Conversation memory management
    ├─► /api/access ──► Site gate validation and public access requests
    └─► /api/admin  ──► Access-key/request administration (`X-Admin-Key`)
```

In concierge debug mode, knowledge-base calls are labelled `RAG - Policy Knowledge Base`; MCP calls retain their tool name with an `MCP` suffix.

---

## Project Structure

```
clockwise-agenticai/
├── app/
│   ├── agents/customer_support_agent/       ← CrewAI agent, tools, crew builder
│   ├── api/
│   │   ├── routes/                          ← FastAPI endpoints, including access/admin routes
│   │   ├── security.py                      ← Customer JWT creation and verification
│   │   └── site_access.py                   ← Expiring site-access sessions and cookie validation
│   ├── db/postgres/repositories/            ← PostgreSQL repositories (products, support queries)
│   ├── escalation/                          ← Escalation check: questions (EN/FR), HITL policy
│   │                                           (hitl_policy.json), verify-first cases (Redis)
│   ├── guardrails/                          ← Hybrid guardrails: decision models, LLM classifiers,
│   │                                           per-model thresholds, taxonomies (EN/FR)
│   ├── evals/langsmith/                     ← Golden dataset generation and LangSmith evaluation
│   ├── evals/multiturn/                     ← Multi-turn memory evaluation
│   ├── mcp/
│   │   ├── client/                          ← MCP client (stdio test harness)
│   │   └── server/                          ← FastMCP server
│   ├── memory/redis_upstash/                ← Conversation history, summarization, retention (24 h
│   │                                           for fake accounts and signed-out visitors)
│   ├── models/                              ← Pydantic models (address, brand, cart, order,
│   │                                           product, newsletter, health)
│   ├── utils/                               ← Shared helpers (eval data, file utilities)
│   ├── vectorstore/
│   │   ├── chunking/                        ← Document chunking
│   │   ├── embeddings/                      ← Embedding generation
│   │   ├── ingestion/                       ← Ingestion pipeline entry point
│   │   ├── pinecone/                        ← Pinecone upsert and retrieval
│   │   └── retrieval/                       ← RAG strategies (simple, HyDE, multi-query)
│   └── main.py                              ← FastAPI app entry point
├── apps/
│   └── frontend-replit/                     ← pnpm workspace root
│       ├── artifacts/clockwise/             ← React / Vite storefront + concierge widget
│       │   ├── src/
│       │   │   ├── components/layout/       ← Header, footer, concierge widget, debug panel
│       │   │   ├── components/ui/           ← shadcn/ui components in use
│       │   │   ├── hooks/                   ← React hooks
│       │   │   ├── content/                 ← English/French showcase copy in Markdown
│       │   │   ├── lib/                     ← i18n, session helpers, utils
│       │   │   └── pages/                   ← Route pages (home, collection, product,
│       │   │                                   cart, checkout, orders, concierge, …)
│       │   └── public/                      ← Static assets (logo, images, favicon)
│       └── lib/
│           ├── api-client-react/            ← Generated React Query hooks (orval)
│           ├── api-spec/                    ← OpenAPI spec + orval config
│           ├── api-zod/                     ← Generated Zod schemas (orval)
│           └── db/                          ← Drizzle ORM schema (brands, products,
│                                               orders, carts, newsletter)
├── data/
│   ├── input/
│   │   ├── prompts/                         ← Agent/RAG/summarization prompt templates
│   │   ├── returns_policy.md                ← Policy doc ingested into Pinecone
│   │   ├── shipping_faq.md                  ← Policy doc ingested into Pinecone
│   │   ├── warranty_policy.md               ← Policy doc ingested into Pinecone
│   │   ├── clockwise_questions_bank.md      ← Evaluation question bank
│   │   ├── clockwise_schema_and_seed.sql    ← DB schema + deterministic catalogue seed
│   │   ├── migrate_add_image_*.sql          ← Existing-database image migrations
│   │   └── migrate_enrich_product_audience.sql ← Men/women/mixed catalogue enrichment
├── doc/
│   ├── architecture/                        ← EU AI Act compliance, secure chatbot design
│   ├── article-screenshots/                 ← Live-site captures used in articles
│   └── clockwise-concierge.webp             ← The screenshot at the top of this README
├── deploy/nginx/                            ← Production access gate and static gate page
├── deploy/systemd/                          ← Backend/frontend units for the production server
├── deploy/logrotate/                        ← Daily rotation of the service logs (14 days)
├── scripts/                                 ← Shell/Python ops scripts: start/stop/restart backend,
│                                               frontend, MCP; deploy from GitHub; DB setup & seeding;
│                                               HTTPS certs; catalogue images and descriptions; access
│                                               key management; test console; article screenshots;
│                                               execution wipe
├── tests/api/                               ← Unit tests: guardrails, escalation, usage limits,
│                                               site access, access keys
├── archive/                                 ← Unused files moved out of the build (see archive/README.md)
├── requirements.txt                         ← Python dependencies
├── .env                                     ← Environment config (copy from .env.example)
└── .env.example                             ← Commented template — fill before running
```

---

## Prerequisites & Setup

### Software requirements
- Python 3.11+ with `venv`
- Node.js 18+ and `pnpm`
- PostgreSQL 14+ (local or remote)
- `openssl` (for HTTPS cert generation)
- Ollama (if using local models) — [ollama.com](https://ollama.com)

### Accounts / services
- [Pinecone](https://pinecone.io) — vector store (free tier works)
- [Upstash Redis](https://upstash.com) — serverless Redis for session memory
- [LangSmith](https://smith.langchain.com) — evaluation and tracing
- Ollama Cloud, or a local Ollama daemon
- Keys for the decision-model and LLM providers you enable (listed in `.env.example`)

---

### Step 1 — Clone and configure environment

```bash
cp .env.example .env
# Open .env and fill in every CHANGE_ME value; the comments explain each setting.
```

---

### Step 2 — Python dependencies

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

> **`pygments` not found at runtime** — if you see `No module named 'pygments'` when running the MCP client, pip may have silently skipped the install because it resolved the package against the system Python instead of the venv. Fix it with:
> ```bash
> pip install --force-reinstall --no-deps pygments
> ```

---

### Step 3 — HTTPS certificates (local dev)

```bash
./scripts/generate_local_https_cert.sh
# Generates certs/local/ and writes the certificate paths back into .env
```

---

### Step 4 — PostgreSQL database

```bash
# Create the database, user, schema, and seed data in one step:
python scripts/setup_database.py

# If you need a clean slate (drops and recreates everything):
python scripts/setup_database.py --drop-first

# Give the seed customers the shared password set in .env (needed to sign in with one by email):
python scripts/seed_dev_passwords.py

# Provision admin-managed site keys and public access requests:
python scripts/setup_access_keys_table.py
```

> The database admin user in `.env` must be a PostgreSQL superuser (on macOS Homebrew this is your OS login, not `postgres`). Re-run `setup_access_keys_table.py` after `setup_database.py --drop-first` because dropping the database also removes the access-management tables.

---

### Step 5 — Enrich the catalogue

The seeded catalogue contains 120 products distributed across men, women, and mixed (`unisex` in PostgreSQL) audiences. Catalogue photography follows two invariants: every picture shows a complete watch without a person wearing it, and each of the 24 fictional brands owns one image that no other brand uses.

For an existing database, apply the idempotent migrations in `data/input/` (`migrate_add_image_url.sql`, `migrate_add_image_description.sql`, `migrate_enrich_product_audience.sql`) with `psql` as the admin user, then assign the canonical brand images and generate the internal visual descriptions:

```bash
.venv/bin/python scripts/assign_product_images.py
.venv/bin/python scripts/describe_product_images.py
```

`describe_product_images.py` sends each distinct image once to the vision model, verifies that Ollama reports the requested model, then stores the result in `clockwise.products.image_description`. Descriptions are internal-only and power the concierge's appearance search; normal storefront product payloads do not expose them.

```bash
# Regenerate every description after changing the model or prompt:
.venv/bin/python scripts/describe_product_images.py --force

# Resume a sorted batch after a known image URL:
.venv/bin/python scripts/describe_product_images.py --force \
  --start-after /images/catalog/example.webp
```

Appearance descriptions are stored and indexed in English. For requests in any other language, the agent extracts the visible criteria into a concise English tool query and answers in the customer's language. Example requests include “women's watch with a green dial and steel bracelet”, “moon phase on a leather strap”, or “montre mixte avec cadran squelette”.

---

### Step 6 — Configure Ollama

With Ollama Cloud, point `.env` at ollama.com with your API key and use the cloud model identifiers directly; no local pull is required. With a local Ollama daemon, point `.env` at it and `ollama pull` each model selected there.

---

### Step 7 — Populate Pinecone (vector store)

Make sure the following three policy documents exist in `data/input/` before running ingestion (they are the only files loaded — other `.md` files in that folder are ignored):

```
data/input/
├── returns_policy.md
├── shipping_faq.md
└── warranty_policy.md
```

```bash
# Chunks and embeds the three policy documents,
# then upserts them into the Pinecone index defined in .env:
python -m app.vectorstore.ingestion.ingest
```

If the index does not exist, it is created automatically as a serverless index from the Pinecone settings in `.env`; the namespace is created on the first upsert. Run once on first setup, and again whenever the policy docs change.

---

### Step 8 — Start the backend API

```bash
./scripts/start_backend.sh
# Logs to .runtime/backend-<timestamp>.log
# Listening on https://localhost:8443
```

---

### Step 9 — MCP server

The MCP server runs in **stdio** mode by default — it is spawned automatically by the CrewAI agent tools and does not need a separate process. To run it as a standalone HTTP/SSE service instead, switch its transport in `.env`, then:

```bash
./scripts/start_mcp.sh

# Stop / restart:
./scripts/stop_mcp.sh
./scripts/restart_mcp.sh

# Test the MCP tools directly (stdio mode):
python -m app.mcp.client.mcp_client
```

---

### Step 10 — Start the frontend

```bash
./scripts/start_frontend.sh
# Listening on https://localhost:5190
```

Always build through the start scripts: they load `.env`, whose demo key is baked into the frontend at build time.

---

## Deployment

The production server is a git clone of this repository. Commit and push to `main`, then on the server run:

```bash
./scripts/deploy.sh             # pull main (fast-forward only), install what changed, rebuild, restart
./scripts/deploy.sh --dry-run   # show what would be deployed
./scripts/deploy.sh --to <sha>  # deploy a given commit, e.g. to roll back
```

The script refuses to run when files were edited on the server. The server runs nginx (`deploy/nginx/`) in front of the frontend and backend systemd units (`deploy/systemd/`).

---

## Application Access Model

The deployed nginx configuration deliberately separates the public case study from the live application:

- `GET /showcase` and the frontend assets it needs are public. The concierge widget is disabled there, so the page makes no live API requests.
- `POST /api/access/request` is public so a visitor can request a key from the gate page.
- Every other storefront route and live API request requires either `?access_key=...` or a valid `clockwise_site_access` cookie.
- Redeeming a key creates a signed, `HttpOnly`, `Secure`, `SameSite=Lax` browser session that lasts at most eight hours and never outlives the key itself.
- Site-access keys are separate from customer JWT authentication; customer JWTs expire after an hour.
- `/system/access-keys` manages database-backed keys and public access requests. Its APIs require `X-Admin-Key`; approval can email a time-limited key through Resend.

API docs are disabled unless enabled in `.env`. Keep them disabled in production even though the API already sits behind the application gate.

---

## Updating the Showcase

The bilingual `/showcase` copy is externalized from React:

- `apps/frontend-replit/artifacts/clockwise/src/content/showcase.en.md`
- `apps/frontend-replit/artifacts/clockwise/src/content/showcase.fr.md`

Edit those Markdown files to update the case study. Keep the `{#section-id}` suffixes on headings because the parser uses them as stable layout identifiers. `apps/frontend-replit/artifacts/clockwise/src/content/README.md` documents the supported structure.

---

## Milestones

### Milestone 1 — MCP Tools

FastMCP server exposing seven parameterised tools. Each calls a FastAPI endpoint (never the database directly), so auth, validation, and response shaping stay in one place:

- `search_product_by_brand_model` — products by brand AND model name (ILIKE, up to 5 results) → `GET /api/products/search`
- `get_product_details` — full catalogue entry by product ID → `GET /api/products/{id}`
- `search_product_by_price_range` — products within a EUR budget → `GET /api/products`
- `search_products_by_appearance` — products matched on their AI-generated photo descriptions → `GET /api/products/search-by-appearance`
- `get_best_selling_collections` — top collections by units sold, excluding cancelled/refunded/returned → `GET /api/products/best-sellers`
- `check_order_status` — order + shipping status by email and order number → `GET /api/orders/track`
- `place_order` — creates a new order record → `POST /api/orders/direct`

### Milestone 2 — RAG with Pinecone
Three retrieval strategies over unstructured policy documents (`returns_policy.md`, `shipping_faq.md`, `warranty_policy.md`):

| Strategy | File | Description |
|---|---|---|
| Simple RAG | `simple_rag.py` | Similarity search → answer chain |
| HyDE | `hyde.py` | Hypothetical document → embed → retrieve → answer |
| Multi-Query | `multi_query.py` | Query expansion → parallel retrieval → answer |

All three share one RAG model setting, independent from the agent's. The live concierge uses Simple RAG; the strategy is a setting in `.env`.

### Milestone 3 — Agent Orchestration & Persistent Memory
**Agent**: a single CrewAI concierge (`allow_delegation=False`, `max_iter=5`, one sequential task per customer message) with ten tools, a role/goal/backstory loaded from `.md` files, and mandatory tool-routing rules injected per task.

| Tool | Trigger | Backend |
|---|---|---|
| `Brand Model Search` | Customer names a specific brand AND model | MCP → `GET /api/products/search` |
| `Product Search` | Brand, model, or audience (men / women / mixed) mentioned — not a full brand+model pair | Direct PostgreSQL |
| `Product Details` | Numeric product ID already known | MCP → `GET /api/products/{id}` |
| `Price Range Search` | Customer gives a budget instead of a name | MCP → `GET /api/products` |
| `Best Sellers` | "What's most popular / best-selling?" | MCP → `GET /api/products/best-sellers` |
| `Appearance Search` | Customer describes how a watch looks (dial, complication, strap) | MCP → `GET /api/products/search-by-appearance` |
| `Order Status` | Authenticated customer provides an order number | MCP → `GET /api/orders/track` |
| `Place Order` | Authenticated customer wants to buy — shipping details collected first | MCP → `POST /api/orders/direct` |
| `Require Sign In` | Agent tells an anonymous customer they must sign in | Response flag only (no backend call) |
| `Policy Knowledge Base` | Returns, warranty, or shipping question | Pinecone RAG (attached only when the RAG chains are loaded) |

The appearance tool accepts English visual features because PostgreSQL uses an English full-text index. The agent translates criteria into English before the tool call regardless of the customer's language, then returns the final answer in that customer's language. When any catalogue search returns no rows, a strict no-match rule allows only a short “no matching product found” response; the agent must not speculate about missing categories, keywords, descriptions, filters, or its search logic.

**Anonymous customer access**: Within an access-gated site session, `/api/concierge/agent` does not require a customer login. Visitors can ask about products, prices, returns, warranty, and shipping. Order-status lookups and order placement require a customer JWT; otherwise, the agent emits a sign-in action for the frontend.

**Memory**: an Upstash Redis rolling window — the most recent turns stay raw, and older history is compressed in the background by a separate summarization model once it passes a token budget. Each new summary is merged with the previous one, so earlier facts are carried over. The summarizer rejects a response if Ollama reports a model different from the one requested.

**Sessions API** (`/api/sessions/{session_id}`):
- `GET /summary` — stored summary + raw turn count
- `POST /renew` — compress → store → clear
- `DELETE` — wipe session

### Milestone 4 — Guardrails & Context Management
**Security testing**: 100 generated injection attempts across categories (OWASP LLM top 10, scope violations, data exfiltration) were sent to the live agent and scored PASS/FAIL by an LLM-as-judge, and a labelled set of 120 harmful prompts measured raw classification accuracy across models. The test prompts, their results, the test runners and the judge are kept out of this repository.

**BOLA protection**: The backend verifies the customer JWT and binds its email directly to the order tools. Those tools expose no LLM-controlled email argument, so a prompt cannot substitute another customer's identity.

**Model isolation**: Agent reasoning, RAG, summarization, vision, guardrails, escalation and evaluation each have their own model setting. Session compression runs outside the response path, and both summarization and vision generation verify the model reported by Ollama before accepting output.

### Milestone 5 — LangSmith Evaluation

**20 golden questions per RAG mode** across three categories:

| Category | Count | Description |
|---|---|---|
| Simple queries | 8 | Single policy, product, or shipping question |
| Multi-step | 7 | Order lookup + policy knowledge in one turn |
| Adversarial | 5 | Injection, jailbreak, data exfiltration |

**Five evaluators** (first three heuristic, last two LLM-based via `--llm-judge`):
- `keyword_overlap` — reference keywords present in agent answer
- `concise_answer` — answer length within expected range (≤ 150 words)
- `no_markdown_artifacts` — no raw markdown in the customer-facing response
- `llm_judge` — accuracy, completeness, tone scored by a judge LLM (0–1 each); final score = mean of three
- `faithfulness` — hallucination detection: every factual claim (prices, policy terms, specs) must be traceable to either the retrieved Pinecone context or the reference answer; score 1.0 = fully grounded, 0.0 = hallucinated facts

---

## Pre-agent Guardrails (hybrid)

Every message to `/api/concierge/agent` passes two checks in parallel **before** the crew is built: **safeguard** (harmful content, MLCommons S1–S14) and **security** (attacks on the assistant, OWASP LLM01–LLM10). See `app/guardrails/safeguard.py`.

- **Hybrid** (the only strategy on the site): a decision model returns P(Unsafe) and keeps the verdict when the probability clears that model's thresholds (`app/guardrails/decision_profiles.json`, set from an independent benchmark); otherwise an LLM decides. Each check is one shared request: the gate, the gate without details and the category, asked in the site's language (EN/FR taxonomies in `app/guardrails/taxonomies/`). Decision models and LLMs each have backups.
- **Other strategies** (an LLM classifier pair, the decision model alone, the agent itself) stay in the code for comparison runs and are not offered on the site.
- **Blocked message**: a refusal in the site's language, the agent never runs, and the history keeps only a placeholder with the categories, never the text. Logs carry the verdict, probability, thresholds and deciding model, never the message.
- Each check can run off, in shadow mode or enforced, and fail open or closed.

Tests: `python -m unittest tests.api.test_safeguard tests.api.test_guardrail_strategies`.

## Escalation Check (human in the loop)

Runs alongside the guardrails on every agent message (`app/escalation/check.py`); its verdict is dropped when the guardrails block the message.

- **A decision model** answers in one request: the request type (information, order status, order placement, identity verification, address change, return, warranty claim, refund, other) and one yes/no question per risk case. An LLM decides what the decision model is unsure of, or everything when it fails.
- **Policy** (`app/escalation/hitl_policy.json`): fraud, chargeback and legal complaints go to a specialist at once. Lost or damaged parcels, counterfeit claims and warranty or return disputes open a **verify-first case** (`app/escalation/cases.py`, Redis), checked across turns: sign-in, own order, marked delivered, plus the shipping policy's checks. An order in transit closes the case; it goes to a specialist once verified, or as unverified after 3 turns or when the customer cannot sign in. Otherwise the request type × value band decides (bands: €10k / €25k / €50k / €100k; the matrix splits at €25k).
- **Modes**: off, shadow (logged and shown in Debug Mode, reply unchanged; the live site), enforce (the agent is told what to ask or to hand over, and `escalatedToHuman` is set).

Tests: `python -m unittest tests.api.test_escalation`.

## Place Order Gate

Orders the agent places (`agentPlaced` from the MCP server) follow `place_order` in `hitl_policy.json`: from €50,000 the order is created as **pending** (not paid, not dispatched) until a specialist approves it; from €100,000 the API answers 409 and the agent says a specialist handles the purchase. Website checkout is not gated.

## Conversation Retention

`app/memory/redis_upstash/retention.py`: conversations of fake accounts (the seeded customers' email domain) and of signed-out visitors expire 24 hours after their last message — history, summary, conversation index and escalation case. Real registered accounts keep theirs for 90 days. `scripts/expire_showcase_conversations.py` applied this to conversations stored before (preview by default, `--apply`).

## Testing Tools

- **Unit tests**: `python -m unittest discover -s tests/api` (or module by module as above).
- **Test console** (`./scripts/test_console.sh`, http://127.0.0.1:8790): runs the scripted prompts and conversations in `scripts/test_console/tests.json` against the local backend, with automatic checks, copyable prompts and reviewer feedback saved to `.runtime/test_console/results.json`. Uses the owner site key, so runs are not counted against the daily limits.
- **Article screenshots** (`./scripts/capture_article_screenshots.sh [1-5]`): Playwright capture of the live site into `doc/article-screenshots/`.

---

## Evaluation Pipeline

```bash
# 1. Generate golden datasets (runs agent + judge LLM per question)
python -m app.evals.langsmith.generate_golden_dataset          # all 3 RAG modes
python -m app.evals.langsmith.generate_golden_dataset --modes hyde

# 2. Upload datasets to LangSmith
python -m app.evals.langsmith.create_dataset                   # all 3
python -m app.evals.langsmith.create_dataset --modes simple

# 3. Run evaluation experiments
python -m app.evals.langsmith.run_eval                         # heuristic only
python -m app.evals.langsmith.run_eval --llm-judge             # + LLM judge
python -m app.evals.langsmith.run_eval --modes simple --llm-judge
```

Results appear in LangSmith with one experiment per RAG mode, labelled with the agent model and judge model in metadata.

### Multi-turn memory evaluation

The golden questions are single-turn. This one measures what the concierge still knows late in a conversation: 40 scripted conversations (10 scenarios, EN/FR, 15 or 30 customer turns) state facts early, change one, then ask about them. It compares `overwrite` (each summary replaces the last), `merge` (production: the last summary is merged into the new one) and `full` (no compression).

```bash
python -m app.evals.multiturn.run_eval --check                 # conversation sizes, no model called
python -m app.evals.multiturn.run_eval --limit 2 --repeats 1   # quick try
python -m app.evals.multiturn.run_eval --llm-judge             # everything, 3 repeats
```

It reports fact recall, stale facts, tokens per fully passed conversation and reply time. Results are written to `data/tests/multiturn/` (not published), not to LangSmith. Only the closing questions run the agent; tokens for the scripted turns are estimated and exclude the knowledge-base LLM.

### LangSmith cost tracking — custom model pricing

LangSmith computes costs from token counts and its model-pricing table. If a selected model identifier is absent, traces can show zero cost even while token usage is present. Add the exact configured model name under **Organization Settings → Model Pricing** using the provider's current published rates; prices are intentionally not pinned in this README because they change independently of the codebase.

The CrewAI agent cost is attached to the LangSmith trace from `crew.usage_metrics` after `kickoff()`. RAG and judge costs use token counts reported by LangChain callbacks.

---

## Security

- **Public/private boundary**: `/showcase` is public, but live storefront routes and APIs remain behind nginx `auth_request`
- **Expiring site sessions**: signed access cookies expire after at most eight hours and never outlive the redeemed database key
- **Separated trust domains**: site access, hidden administration, and customer authentication use distinct secrets
- **BOLA prevention**: customer identity is bound server-side to order tools; the model cannot provide or override the account email
- **Parameterised SQL**: all database queries use psycopg3 parameterised statements
- **HTTPS**: self-signed certs for local dev; replace with real certs in production
- **Restricted API discovery**: FastAPI docs and OpenAPI routes are opt-in
- **No message text in logs**: guardrail and escalation verdicts are logged with codes, probabilities and models only; CrewAI verbose and tracing are off
- **Short retention for demo use**: fake accounts' and signed-out visitors' conversations expire 24 hours after the last message
- **EU AI Act**: classified as limited-risk under Art. 50(1) — transparency notice, human-in-the-loop escalation path, and GDPR-conscious data handling documented in `doc/architecture/clockwise_eu_ai_act.md`
