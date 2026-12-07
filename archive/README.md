# Archive

Files no longer used by the running application, moved here on 2026-12-02 after a code
inventory (what the API imports, what the frontend imports, what the settings point to).
Each file keeps its original path under `archive/`, so it can be restored with
`git mv archive/<path> <path>`. Nothing here is built, imported or deployed.

| Archived | Why |
|---|---|
| `app/models/serialization.py` | Never imported |
| `apps/frontend-replit/.../components/layout/safeguard-debug-line.tsx` | Old guardrail debug lines and the strategy selector; replaced by `chat-debug-panel.tsx`, selector removed (the site uses the hybrid strategy only) |
| `apps/frontend-replit/.../components/ui/*.tsx` (40 files) | shadcn/ui components that no page or component imports |
| `data/input/prompts/clockwise_hyde_prompt.md`, `clockwise_multi_query_prompt.md` | Superseded by the `_only` versions that `.env` points to |
| `data/input/prompts/clockwise_guardrail_scope.md`, `clockwise_prompt_injection_scope_ids.json` | Not loaded by any code (the guardrail scope lives in `app/guardrails/taxonomies/prompt_injection_gs.json`) |
| `app/guardrails/taxonomies/security_gate_owasp4_v3.json`, `security_risks_owasp4_v3.json` | Older four-risk OWASP lists, replaced by the ten-risk `owasp10_v3full` files |
| `doc/jev-typsafe-tests.md` | Early test-planning notes for the decision-model comparison (archived 2026-12-07) |
| `apps/frontend-replit/replit.md` | Notes from the original Replit scaffold; they describe a setup the app no longer uses (archived 2026-12-07) |

Kept in place on purpose (used, but not by the live site's default settings): the classifier,
decision-only and agent guardrail strategies, HyDE and Multi-Query RAG, `/api/concierge/chat`,
the LangSmith evaluation scripts, the Pinecone ingestion pipeline and the MCP test client.

Known gap left as is: `PREPROMPT_WITH_CONTEXT_FILE` in `.env` points to a file that does not
exist; only Multi-Query RAG uses it.
