# EU AI Act Compliance — Clockwise AI Concierge

> **Regulation reference:** Regulation (EU) 2024/1689 of the European Parliament and of the Council of 13 June 2024 — Artificial Intelligence Act (OJ L 2024/1689, 12.7.2024). In force: 1 August 2024. Fully applicable: 2 August 2026.

Clockwise is a portfolio project: a fictional retailer, fictional brands and seeded fake customers. This document assesses it as if it were deployed for real, to show what the obligations would require.

---

## Risk Classification

The Clockwise AI concierge falls under **limited-risk** per **Article 6** and **Article 50**. It is a conversational AI that interacts with natural persons in a customer service context (luxury watch eCommerce).

It is **not high-risk** — that tier is defined by **Article 6(2)** in conjunction with **Annex III**. None of the eight Annex III categories (biometric systems, critical infrastructure, education, employment, essential services, law enforcement, migration, justice/democracy) applies to a luxury retail chatbot.

| Tier | EU AI Act reference | Applies? | Reason |
|---|---|---|---|
| Prohibited | Art. 5(1)(a)–(f) | No | No biometric categorisation, social scoring, subliminal manipulation, or real-time remote biometric ID |
| High-risk | Art. 6(2) + Annex III | No | Not in a regulated sector category |
| Limited-risk | Art. 50(1) | **Yes** | Conversational AI interacting directly with natural persons |
| Minimal / no risk | Art. 6 a contrario | No | Explicit human interaction triggers Art. 50 obligations |

---

## Requirements and Current Code Status

### 1. AI Disclosure to Users

**Reference: Art. 50(1) — mandatory for deployers and providers**

> *"Providers of AI systems intended to interact directly with natural persons shall ensure those systems are designed and developed in such a way that the natural persons concerned are informed that they are interacting with an AI system, unless this is obvious from the point of view of a natural person who is reasonably well-informed, observant and prudent."*
> — Art. 50(1), Reg. (EU) 2024/1689

Recital 132 clarifies this applies to chatbots and virtual assistants regardless of whether the user could infer AI involvement — disclosure must be explicit and timely, at or before the first exchange.

**Status: Implemented (frontend)**

- The concierge's first message is a fixed disclosure: *"I am an AI concierge — an automated assistant, not a human advisor."* (`i18n/en.ts` → `concierge.welcome`), shown before the visitor can send anything.
- A persistent disclaimer sits under the widget input on every turn (`concierge.widgetDisclaimer` — "AI assistant — responses may not be perfect").
- The full-page concierge additionally renders `concierge.aiDisclosure` — "Automated AI, not human advice (EU AI Act Art. 50) — contact us directly for high-value purchases."
- Still open (defence in depth, not required): the API (`POST /api/concierge/agent`) neither enforces nor signals disclosure, so an alternative client could omit it.

Relevant files:
- [apps/frontend-replit/artifacts/clockwise/src/components/layout/concierge-widget.tsx](../../apps/frontend-replit/artifacts/clockwise/src/components/layout/concierge-widget.tsx)
- [apps/frontend-replit/artifacts/clockwise/src/pages/concierge.tsx](../../apps/frontend-replit/artifacts/clockwise/src/pages/concierge.tsx)
- [apps/frontend-replit/artifacts/clockwise/src/lib/i18n/en.ts](../../apps/frontend-replit/artifacts/clockwise/src/lib/i18n/en.ts)

---

### 2. Human Escalation Path

**Reference: Art. 50(1) + Recital 132; GDPR Art. 22(3)**

Art. 50(1) implies that users must not be trapped in an AI-only interaction for consequential matters. GDPR Art. 22(3) independently requires that when automated processing produces significant effects on a person (order denial, warranty refusal, return rejection), the data subject must have the right to obtain human intervention.

**Status: Decision implemented; human handoff not yet connected**

What is in place:
- **Escalation check on every agent message** ([app/escalation/check.py](../../app/escalation/check.py)), run in parallel with the guardrails. A decision model classifies the request type (information, order status, order placement, identity verification, address change, return, warranty claim, refund, other) and answers one yes/no question per risk case; an LLM decides what the decision model is unsure of.
- **Explicit policy** ([app/escalation/hitl_policy.json](../../app/escalation/hitl_policy.json)): fraud, chargeback and legal complaints go to a specialist at once; lost or damaged parcels, counterfeit claims and warranty or return disputes open a **verify-first case** ([app/escalation/cases.py](../../app/escalation/cases.py)) that checks sign-in, ownership and delivery status across turns before handing over; otherwise the request type × order value band decides.
- **Order value gate**: an order placed by the agent from €50,000 is created as *pending* (not paid, not dispatched) until a person approves it; from €100,000 the API refuses it (HTTP 409) and the agent says a specialist handles the purchase.
- **Modes**: the live site runs the check in *shadow* mode — the decision is logged and shown in Debug Mode, the reply is unchanged. In *enforce* mode the agent is told what to ask or to hand over, and `escalatedToHuman` is set on the reply.

What is missing:
- A downstream action when a conversation is handed over (support ticket, email, live chat): `escalatedToHuman` reflects the decision, not a delivered handoff.
- A review screen for pending orders; today they are visible only in the database.
- Moving the check from shadow to enforce once its decisions have been reviewed.

---

### 3. Accuracy and Hallucination Prevention

**Reference: Art. 50(1) (deployer transparency); Art. 13(1) (accuracy for high-risk, best practice for limited-risk); Recital 132**

Art. 50(1) requires that users be informed in a way that lets them make an informed decision — which presupposes the information provided is accurate. A price hallucination that influences a purchasing decision (e.g., agent stating 4,200 € instead of 9,250 € for the Beaumont & Cie Nocturne Classic) directly undermines this obligation and may constitute a misleading commercial practice under Directive 2005/29/EC.

**Status: Covered**

- Catalogue answers come from tools: ten tools return exact prices, stock and order data from PostgreSQL, and the agent is instructed not to guess prices or availability from memory. When a search returns nothing, a strict rule allows only a short "no matching product found" reply.
- Policy answers are grounded in the Pinecone knowledge base (returns, shipping, warranty), not model memory.
- The LangSmith evaluation pipeline scores answers with heuristic evaluators, an LLM judge and a faithfulness check that flags any claim not traceable to the retrieved context or the reference answer.

Relevant files:
- [app/agents/customer_support_agent/crewai_agent_tools.py](../../app/agents/customer_support_agent/crewai_agent_tools.py)
- [app/evals/langsmith/evaluators.py](../../app/evals/langsmith/evaluators.py)
- [app/evals/langsmith/llm_judge_eval.py](../../app/evals/langsmith/llm_judge_eval.py)

---

### 4. Harmful Content and Attacks on the Assistant

**Reference: Art. 50(1) (informed interaction); Art. 15 (robustness and cybersecurity, best practice for limited-risk); GDPR Art. 32 (security of processing)**

**Status: Covered (enforced on the live site)**

Every message passes two checks before the agent runs ([app/guardrails/safeguard.py](../../app/guardrails/safeguard.py)): **safety** (harmful content, MLCommons S1–S14) and **security** (attacks on the assistant, OWASP LLM01–LLM10). A decision model scores each message and keeps its verdict when the probability clears thresholds calibrated on an independent benchmark ([decision_profiles.json](../../app/guardrails/decision_profiles.json)); otherwise an LLM decides. Decision models and LLMs each have backups.

A blocked message gets a refusal in the visitor's language; the agent never runs and the history keeps only a placeholder with the categories, never the text. Structurally, the order tools have no customer-email argument (see section 6), so a successful injection still cannot reach another customer's data.

---

### 5. Logging, Retention and Auditability

**Reference: Art. 12(1)–(2) (high-risk record-keeping, informing best practice); Art. 26(6) (deployer logs); Art. 72 (post-market monitoring); GDPR Art. 5(1)(c) and (e) (data minimisation, storage limitation)**

Art. 12 is mandatory only for high-risk systems, but Art. 26(6) requires deployers to keep logs of the operation of their AI system to the extent they have control over such logging.

**Status: Partial**

What is in place:
- **Decision logs**: one line per guardrail check and per escalation check, with the verdict, probability, thresholds, deciding model and latency — never the message text.
- **Retention**: conversations of fake accounts and signed-out visitors expire 24 hours after their last message (history, summary, conversation index and escalation case); real registered accounts keep theirs for 90 days ([retention.py](../../app/memory/redis_upstash/retention.py)).
- **Evaluation records**: LangSmith experiments record the agent model, RAG mode and judge model per run.
- **Traces**: with LangSmith tracing on, LangChain calls (policy knowledge base, summarization) are sent to LangSmith, a third-party processor.

What is missing:
- The agent's own reply and model are not written to an audit log (only to the conversation history, which expires).
- A documented retention period for server logs and LangSmith traces.

---

### 6. Data Access Controls — BOLA Prevention

**Reference: Art. 10(5) (data governance); Art. 26(5) (deployer data obligations); GDPR Art. 5(1)(f) (integrity and confidentiality); GDPR Art. 25 (data protection by design)**

GDPR Art. 25 mandates data protection by design — preventing one customer from accessing another customer's order data is a baseline requirement.

**Status: Covered**

```
Signed customer token (optional) → identity decoded server-side → bound onto the order tools (no email argument) → database ownership check
```

1. Product, policy and shipping questions work without signing in. Order lookups and order placement require a signed customer token; without one, the agent asks the visitor to sign in.
2. The backend decodes the token and binds the customer's email **onto the order tool instances**. The tool input schemas have no email field, so a prompt has nothing to fill or override.
3. The order API returns an order only when it belongs to that customer.

Full design: [secure_chatbot.md](secure_chatbot.md)

---

### 7. No Prohibited Practices

**Reference: Art. 5(1)(a)–(f) — exhaustive list of prohibited AI practices**

| Sub-article | Prohibition | Status |
|---|---|---|
| Art. 5(1)(a) | Subliminal techniques that distort behaviour without awareness | Not present |
| Art. 5(1)(b) | Exploiting vulnerabilities of specific groups | Not present |
| Art. 5(1)(c) | Social scoring by public authorities | Not applicable (private sector) |
| Art. 5(1)(d) | Real-time remote biometric identification in public spaces | Not applicable |
| Art. 5(1)(e) | Biometric categorisation inferring sensitive attributes | Not present |
| Art. 5(1)(f) | Emotion recognition in workplace or education | Not applicable |

**Status: Covered (no violations in current scope)**

**Watch point — Art. 5(1)(a) + Recital 44:** If the concierge is extended to make proactive product recommendations based on inferred personal characteristics (loyalty tier, purchase history, browsing behaviour) using techniques the user is unaware of, that may engage Art. 5(1)(a). Any such feature must be disclosed and must not be designed to override rational decision-making.

---

### 8. General-Purpose AI Model Obligations

**Reference: Art. 51–55; Art. 25 (deployer becomes provider when substantially modifying a high-risk system)**

Clockwise is a **deployer** of third-party models, not a provider. Under Art. 53, obligations to maintain technical documentation, provide training data summaries, and publish a copyright policy fall on the model providers. Art. 55 adds systemic-risk obligations for the largest models.

**Status: Delegated to providers — verification required**

| Provider | Role in the live path |
|---|---|
| Ollama Cloud | Hosted open-weight models: agent reasoning, RAG answers, summarization, catalogue vision, the guardrails' and escalation check's LLM |
| Anthropic | Backup LLM for the agent and the guardrails |
| Decision-model providers (TypeSafe, Perplexity, GLiDE) | Typed classification for the guardrails and the escalation check; not general-purpose text generation |
| Pinecone | Hosted embedding model for the policy knowledge base |

Action required: verify each provider's published EU AI Act statement and model documentation (Art. 53(1)(b)) for the models actually in use. All inference runs on the providers' hosted services and no model is fine-tuned, so Clockwise does not become a provider of a GPAI model.

---

### 9. Technical Documentation

**Reference: Art. 11 + Annex IV (high-risk mandatory); Art. 13(1) (transparency obligation for limited-risk); Art. 50(1) (deployer transparency, implying documented system scope)**

At limited-risk, Art. 13(1) and Art. 50(1) together imply that the deployer must be able to demonstrate what the system does, its limitations, and under what conditions it operates — in practice a system card.

**Status: Partial**

Existing documentation:
- [README.md](../../README.md) — architecture, tools, guardrails, escalation, retention
- [secure_chatbot.md](secure_chatbot.md) — identity, BOLA prevention, access layers
- This document
- The public case study at `/showcase` — scope, product decisions, limitations
- LangSmith experiment records — evaluation methodology and scores

What is missing:
- A single system card: intended purpose, capabilities, known limitations, models used, provenance of the underlying models, intended users and prohibited uses.

---

## Compliance Summary

| Requirement | EU AI Act reference | Status | Gap |
|---|---|---|---|
| AI disclosure to users | Art. 50(1); Recital 132 | Implemented (frontend) | No API-level disclosure field |
| Human escalation path | Art. 50(1); GDPR Art. 22(3) | Decision implemented (shadow on the live site); high-value order gate live | No ticket, email or live-chat handoff yet |
| Accuracy / hallucination prevention | Art. 50(1); Art. 13(1); Recital 132 | Covered | — |
| Harmful content and attacks | Art. 15 (practice); GDPR Art. 32 | Covered (enforced) | — |
| Logging, retention, auditability | Art. 26(6); Art. 72; GDPR Art. 5(1)(e) | Partial | Agent replies not in an audit log; log and trace retention undocumented |
| Data access controls (BOLA) | Art. 26(5); GDPR Art. 5(1)(f); GDPR Art. 25 | Covered | — |
| No prohibited manipulation | Art. 5(1)(a)–(f) | Covered | Watch point if personalised recommendations are added |
| GPAI provider compliance | Art. 51–55 | Delegated | Verify each provider's statement |
| Technical documentation / system card | Art. 13(1); Art. 50(1); Art. 11 + Annex IV (practice) | Partial | System card missing |

---

## Next Actions

1. **Human handoff** — connect a handed-over conversation to a real action (ticket or email) and add a review screen for pending orders; then move the escalation check from shadow to enforce. Obligation: **Art. 50(1) + GDPR Art. 22(3)**.
2. **Audit log** — record each reply's model, RAG mode and timestamp in a structured log with a stated retention period. Obligation: **Art. 26(6); Art. 72**.
3. **Verify provider compliance** — collect each provider's EU AI Act documentation for the models in use. Obligation: **Art. 53; Art. 55** (on providers, verified by deployer due diligence).
4. **System card** — document purpose, limitations, data processed and model provenance. Obligation: **Art. 13(1); Art. 50(1)**.
