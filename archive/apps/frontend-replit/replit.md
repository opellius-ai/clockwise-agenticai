# Clockwise — Luxury Watch eCommerce

A production-ready European luxury watch boutique selling authenticated timepieces to collectors, executives, and gift buyers across Europe. Dark-palette, editorial aesthetic with a private concierge experience.

## Run & Operate

- `pnpm --filter @workspace/clockwise run dev` — run the frontend (auto-assigned port)
- `pnpm --filter @workspace/api-server run dev` — run the API server (port 8080)
- `pnpm run typecheck` — full typecheck across all packages
- `pnpm run build` — typecheck + build all packages
- `pnpm --filter @workspace/api-spec run codegen` — regenerate API hooks and Zod schemas from the OpenAPI spec
- `pnpm --filter @workspace/db run push` — push DB schema changes (dev only)
- Required env: `DATABASE_URL` — Postgres connection string (auto-provisioned)

## Stack

- pnpm workspaces, Node.js 24, TypeScript 5.9
- Frontend: React + Vite (wouter routing, TanStack Query, shadcn/ui, Framer Motion)
- API: Express 5 at `/api`
- DB: PostgreSQL + Drizzle ORM
- Validation: Zod (`zod/v4`), `drizzle-zod`
- API codegen: Orval (from OpenAPI spec)
- Build: esbuild (CJS bundle)

## Where things live

- `lib/api-spec/openapi.yaml` — single source of truth for all API contracts
- `lib/db/src/schema/` — products.ts, brands.ts, carts.ts, orders.ts, newsletter.ts
- `artifacts/clockwise/src/` — React frontend (pages, components, hooks)
- `artifacts/api-server/src/routes/` — products, brands, cart, orders, concierge, newsletter

## Architecture decisions

- API-first: OpenAPI spec → Orval codegen → typed React Query hooks in frontend
- Cart state is session-based (localStorage UUID) — no auth required to shop
- Concierge chat is a rule-based router (not LLM yet): detects intent from message, routes to FAQ/product/order handlers; order details require email+orderNumber verification before revealing
- Order tracking requires verified email + order number — privacy-first, no data leakage
- All prices in EUR (numeric, precision 12, scale 2 in DB; parsed to float in API responses)

## Product Catalog (15 watches seeded)

Verdier & Fils, Château Solane, Belmont Chronométrie, Aurelian Genève, Castellane Frères, Vertholt Genève, Sévigné Chronométrie, Reinholt Genève, and other invented Clockwise house brands. Filters: brand, price range, movement, case material, condition, availability.

## Pages

Home, Collection (with filters), Product Detail, Brands/Maisons, About/Heritage, Concierge Chat, Cart, Checkout, Order Confirmation, Order Tracking, Account, Returns & Warranty, FAQ, Admin Dashboard (placeholder), 404

## Future integrations (architecture ready)

- PostgreSQL: structured data (products, orders, customers) ✅ in use
- Pinecone: policy retrieval (warranty/returns/FAQ vector search) — placeholder
- Upstash Redis: persistent chat memory per session — placeholder
- LangSmith: tracing/evaluation/cost monitoring — placeholder
- Python MCP server: database operations — placeholder
- Provider-agnostic LLM: replace rule-based concierge with real LLM — placeholder

## User preferences

- Luxury aesthetic: deep black backgrounds, ivory text, champagne gold accents
- Dark-first design (dark mode default)
- Never expose internal tool names to concierge users
- Never invent order status, warranty terms, prices, or delivery dates
- No emojis in the UI

## Gotchas

- After OpenAPI spec changes: always re-run `pnpm --filter @workspace/api-spec run codegen` then `pnpm run typecheck:libs`
- Body schema names must NOT match `<OperationIdPascal>Body` (Orval collision) — use entity-shaped names (e.g. `CartItemInput`, not `AddCartItemBody`)
- Response schema names must NOT match `<OperationIdPascal>Response` — caused collision for `ConciergeChatResponse` → renamed to `ConciergeReply`
- API server DB imports: rebuild lib declarations with `pnpm run typecheck:libs` before running typecheck on api-server if schema changed
- Cart sessionId is stored in localStorage as a UUID (`crypto.randomUUID()`)

## Pointers

- See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details
