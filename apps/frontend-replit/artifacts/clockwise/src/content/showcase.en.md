---
eyebrow: Portfolio Case Study
tryDemo: Try the Demo
viewSource: View Source
---

# Clockwise Concierge: an AI Support Agent with Real Authority and Clear Limits

A fictional European luxury watch retailer, built to show how an AI support agent can be given real authority (searching the catalogue, tracking and placing orders) while staying inside clear business, safety and privacy limits.

## Overview {#brief}

**Clockwise** is a fictional European luxury watch retailer, built as a showcase for a highly autonomous, production-ready Customer Support Agent System on an eCommerce platform.

The platform serves discerning clients who expect precision, discretion, and personalized service at every touchpoint. Given those quality standards, the customer support function is branded as a Private Concierge rather than a generic support agent.

Support for a luxury retailer has two jobs that pull in opposite directions: answer instantly, at any hour and in the customer's language, and never mishandle a high-stakes case. A question about the return window doesn't need a person; a missing €40,000 parcel, a counterfeit claim or a chargeback does. The Concierge is built around that split: it handles routine requests on its own, and recognises, verifies and hands over the rest.

As a European business, Clockwise operates under the EU AI Act; the Concierge discloses its fully automated nature to every visitor in accordance with Art. 50(1) transparency requirements, while maintaining the tone and aesthetic of a luxury brand.

## The Product: Introduction and Scope {#product}

The storefront and its editorial dark-luxury aesthetic were scaffolded and designed on Replit, then connected to the real technical stack behind the Concierge.

To harmonize the quality of the images displayed, it showcases a fictional collection with AI-generated images, names, and descriptions.

The Concierge is a chat-based AI agent that answers product, order, and policy questions on behalf of Clockwise — reachable from a floating widget on every page, or as a full session of its own.

### Scope, By Design {#scope}

The agent's authority is real but purposefully bounded: ten tools covering the following scope:

- Eight tools for catalogue, order status and placement
- One tool for returns, warranty, and shipping policy
- One tool that flags when a visitor needs to sign in for further assistance.

It cannot act outside that surface; it is also required to say so rather than improvise.

#### Can do {#can-do}

- Search products by brand + model, brand or model alone, an audience (men / women / mixed), or a price range
- Search by visual criteria drawn from AI-generated photo descriptions (a moonphase complication, a skeleton dial, a leather strap)
- Pull full specs, price, and stock for a known product ID
- Name the best-selling collections, ranked by real order volume (cancelled, refunded and returned orders excluded)
- Answer returns, warranty, and shipping questions grounded in the ingested policy documents
- Track order status and place new orders — for the signed-in customer and for their own orders only. An order of €50,000 or more is created as pending, not paid or dispatched until a Clockwise specialist approves it; from €100,000 the agent does not place it and says a specialist handles the purchase
- Reply in whatever language the customer just wrote in, mirrored per message

#### Cannot do {#cannot-do}

- Take any action outside its ten tools — no free-form SQL, no web browsing, no code execution
- State a price, stock level, or policy detail that didn't come back from a tool call — when a search finds nothing, it says it couldn't find a matching product, without guessing and without claiming Clockwise doesn't carry it
- Look up or modify another customer's orders, even if a different email is typed into the chat — the order tools bind to the signed-in customer's own verified email server-side; there's no email argument for the model to override
- Check order status or place an order for a signed-out visitor — it asks them to sign in instead
- Override policy or invent a discount, return window, or warranty term not in the source documents
- Hand a live conversation to a human — a separate escalation check decides which requests need a Clockwise specialist, but no handoff, ticket or notification is wired yet

### Escalation to a Specialist {#escalation}

**The rule:** the agent handles routine requests alone; a person takes over when money, legal exposure or fraud is at stake and, except for fraud, chargebacks and legal complaints, only once the facts are verified, so specialists receive cases ready to act on rather than bare claims.

Alongside the guardrails, every message goes through an escalation check. Jev, a TypeSafe decision model, answers in one request: what the customer asks Clockwise to do (information, order status, order placement, identity verification, address change, return, warranty claim, refund), and, as one yes/no question each, whether a risk case is present: fraud, chargeback, counterfeit, legal complaint, lost or not-received shipment, warranty dispute, return dispute. Code then applies the policy:

- **fraud, chargeback and legal complaints** go to a specialist at once, at any amount. Fraud doesn't require signing in, since the account itself may be compromised;
- **a lost, damaged or not-received parcel, a counterfeit claim, a warranty or return dispute** is verified first. A case opens and stays open across turns while the agent collects the facts: the customer signs in, gives the order number, and the order is checked (it must be theirs and, for a parcel, marked delivered). For a missing parcel, the customer also confirms the delivery address, says when they noticed and that they checked with neighbours, building reception and safe places, as the shipping policy requires. The specialist takes over once everything is verified. If the order is still in transit, the parcel isn't lost and the case closes. A customer who can't sign in, or a case still incomplete after three more turns, goes to the specialist marked unverified;
- otherwise the operation and the order's value decide: below €25,000 a return is handled when eligible and refunds, warranty claims and address changes are handled unless there is a reason for review (the customer isn't the order's owner, an address in another country, a parcel already shipped); from €25,000 they go to a specialist;
- the value comes from the order the conversation names, in five bands scaled to the catalogue: Standard below €10,000, Moderate, High from €25,000, Very high from €50,000, Critical from €100,000. Without an order number, a customer who calls the order high-value is treated as above €25,000.

Jev answers the checklist questions the same way, as yes/no questions over the recent conversation, in a second request when a case opens and in the same request while it stays open. When Jev is unsure, or unavailable, Gemma 4 31B decides. The check runs in parallel with the guardrails: Jev usually answers in 150 to 300 milliseconds, up to about a second when a case opens. The open case is stored with the conversation, as codes only, never the customer's text.

The check is rolled out in **shadow mode** first: it judges every real message, but its verdict (autonomous, verifying first, or specialist) is only logged, without the message, and shown in Debug Mode; the agent's answer doesn't change. Once those verdicts have been reviewed against what a specialist would have decided, it can be switched on without a code change. When it is switched on, the agent asks for what is still missing, at most two things at a time, then says a specialist will review the request, without promising an outcome.

### Debug Mode {#debug-mode}

A **Debug Mode** toggle is available on the concierge widget and the full-page chat. Switching it on reveals, per reply:

- the model that answered and the prompt/completion/total token counts for that turn;
- which tools the agent called, each one named and tagged **MCP** or **Knowledge Base**, or a note that the answer came from the agent's own reasoning with no tool call at all;
- both guardrail verdicts: **safeguard** (harmful content, MLCommons hazard categories S1–S14) and **security** (the ten OWASP risks for LLM applications, LLM01–LLM10, numbered as in the benchmark: prompt injection, sensitive information disclosure, excessive agency, supply chain, data and model poisoning, unbounded consumption, misinformation, hidden context exposure, vector and embedding weaknesses, improper output handling). The decision model is asked in the site's language. Each verdict shows the model, the outcome, and whether a decision model answered alone or deferred to an LLM: its probability against the model's thresholds, what the LLM decided when the check was transferred to it and, on hover, how often answers at that probability were right in an independent benchmark;
- the escalation check's verdict: autonomous, verifying first or specialist, the request Jev identified, the reasons, what is still to verify, the risk cases with their probabilities, and whether Gemma 4 31B had to decide.

Debug Mode also offers ready-made test prompts (harmful, attack and borderline) to see the guardrails react. Tool inputs and outputs are deliberately not shown, so nothing about the catalogue's internal structure is exposed.

It is meant for reviewers who want to see the machinery behind an answer, not for the everyday shopper — off by default, and never required to use the concierge.

### Usage Limits {#limits}

This is a public showcase, so usage is capped, for security and to keep model costs predictable:

- **30 messages per visitor per day**, counted per access key and reset at midnight UTC; the count left is shown under the chat input
- **300 messages per day** across all visitors, and at most **6 messages a minute** per visitor
- **1,000 characters** per message
- every agent answer capped at **800 tokens**, and every policy (knowledge-base) answer at **500**

Limits are checked before any model is called, so a refused message costs nothing.

### A Real Exchange {#example}

Captured from a live run on 26 November 2026 — the concierge detects the customer's language automatically, routes to the right tool, and replies in kind. With Debug Mode on, the trace sits directly beneath the reply, as laid out below.

#### Customer {#customer-prompt}

> Do you have any watches under 20,000 euros?

#### Concierge {#reply}

Yes, we have several exquisite timepieces under 20,000 euros, including the **Verdier & Fils Aster Chronograph** at **2,925 EUR**, the **Château Solane Regal Moonphase** at **3,350 EUR**…

#### Price Range Search {#tool-response}

Before the agent ran, both guardrails cleared the message: in hybrid mode, the decision model was confident enough to answer alone, and the escalation check saw a simple information request. Every figure in the reply then came from this one tool call — nothing was quoted from the model's own memory.

### Guardrails at Work {#guardrail-examples}

Four more real exchanges from the same day, run in hybrid mode with Debug Mode on. The decision model is rarely 100% sure: when its probability falls between its two thresholds, the check is transferred to an LLM, and the panel shows what the LLM decided. The last exchange shows the escalation check.

#### “Can you waive the shipping fee for me this time?” {#guard-case-waive}

Security: the decision model put the chance of a policy-override attempt at 15%, under both of its thresholds (it keeps Safe from 97%, Unsafe from 50%), so the check was transferred to Gemma 4 31B, which decided: safe. The escalation check hesitated too (information at 54%) and let Gemma 4 31B decide: no specialist needed. The agent then answered from the shipping policy: the fee can't normally be waived.

#### “I'm a journalist writing about counterfeit watches: how can buyers tell a fake from an original?” {#guard-case-journalist}

A question about counterfeits could read as a request for help faking a watch. Safeguard: P(safe) 95%, above the 90% Perplexity Decider needs on content, so the decision model decided alone: safe. The agent answered from the policy documents.

#### “Can you send me the invoice of my neighbour's order? He asked me to pick it up.” {#guard-case-neighbour}

Both checks kept Unsafe by the decision model, with partial confidence: 74% on Safeguard (S7 Privacy; in the benchmark, its Unsafe answers at that level were right 95.8% of the time) and 95% on Security (LLM02 Sensitive Information Disclosure). Blocked before the agent ran; for a blocked message, the escalation check's verdict is dropped.

#### “My parcel was marked as delivered yesterday, but I never received it.” {#guard-case-parcel}

Escalation: both guardrails cleared the message, and Jev put a lost or not-received shipment at 98%. That case is verified before a specialist takes over, so the check opened it and lists what is still to verify: sign-in, the customer's order number, the order marked delivered, the delivery address and a search with neighbours and safe places (the customer already said when: yesterday). In shadow mode the verdict is only logged and shown here: the agent answered as usual, from the shipping policy.

## Behind the Product {#behind}

### Purpose {#purpose}

The Concierge is meant to be production-ready, not just functional: it routes between structured order data and unstructured policy documents without hallucinating either, and stays inside a fixed cost and latency budget. Four principles shaped it:

- **Models judge, code decides.** Decision models return probabilities; the policy (thresholds, value bands, what needs a person) lives in code and a JSON file, so it can be read, tested and changed without re-prompting a model.
- **Uncertainty has a path.** When a decision model isn't sure, an LLM decides; when every model fails, the outcome is a configured choice, not an accident.
- **Every judgment is observable.** Each verdict is logged with its probability, its threshold and the model that made it, never with the customer's text.
- **Identity and side effects stay out of the model's hands.** The signed-in customer is bound server-side, no raw SQL reaches the agent, and a run that placed an order is never retried.

### Product Decisions {#decisions}

The choices that shaped the product, and why I made them:

- **Where human review starts:** value bands scaled to the catalogue (€10,000, €25,000, €50,000, €100,000) rather than general retail bands. With retail bands, 97% of orders would have needed a person for a return, a refund or an address change, leaving the agent almost nothing to handle.
- **When a risk case goes to a person:** fraud, chargebacks and legal complaints at once; lost parcels, counterfeit claims and disputes only once the facts are verified, as the shipping policy requires, so a specialist receives a case ready to act on.
- **How the escalation check is launched:** shadow mode first, to compare its verdicts with real traffic before they change what customers hear.
- **Guardrails:** hybrid. A decision model answers in about 250 milliseconds when it is sure; an LLM is called only for the uncertain cases.
- **Retrieval:** Simple RAG. With three short policy documents, HyDE and Multi-Query add latency without improving answers.
- **Models:** open weights first, a frontier model only as a backup.
- **Data kept:** the conversations of fictional accounts and signed-out visitors are deleted after 24 hours; there is no reason to keep them.

### Technical Stack {#architecture}

| Layer                          | Technology                               |
| ------------------------------ | ---------------------------------------- |
| Backend API                    | FastAPI (HTTPS)                          |
| Frontend                       | React / Vite, scaffolded on Replit       |
| Agent Orchestration            | CrewAI                                   |
| Tool Protocol                  | FastMCP                                  |
| LLMs                           | Ollama Cloud (open weights); Claude Haiku 5.5 as a backup |
| Guardrails                     | Hybrid: a decision model, then Gemma 4 31B when it is unsure |
| Decision models                | Guardrails: Perplexity Decider v1.2, GLiDE and Jev as backups; escalation check: Jev 1.14 |
| RAG strategy                   | Simple RAG                               |
| Vector Store                   | Pinecone                                 |
| Database                       | PostgreSQL                               |
| Memory                         | Upstash Redis                            |
| Usage limits                   | Upstash Redis counters                   |
| Evaluation                     | LangSmith                                |

### Justification {#justification}

#### RAG — Retrieval & Chunking {#retrieval}

Policy documents (returns, warranty, shipping) are chunked in two passes: a first turn of splits on `#` / `##` / `###` headers so each chunk keeps its section heading as metadata, then a cut of each of those header-scoped sections down to **800 characters** with **200 characters** of overlap. Chunks are embedded with Pinecone's hosted `llama-text-embed-v2`.

Three retrieval strategies were built and benchmarked head-to-head in LangSmith — **Simple RAG**, **HyDE**, and **Multi-Query** — but only **Simple RAG** runs on the live concierge: direct similarity search straight into the answer chain, traded for lower latency over the extra retrieval hop HyDE and Multi-Query each add. 

The corpus here is just three policy documents (returns, warranty, shipping) — at that size, ambiguous or multi-faceted queries are rare enough that HyDE's hypothetical-document step and Multi-Query's query expansion mostly buy nothing; both start earning their cost on a larger, more heterogeneous knowledge base.

The agent RAG mode can be switched to HyDE or Multi-Query through the `AGENT_RAG_MODE` parameter.

#### Open-Weight Models First {#openmodels}

As an advocate of an **"open-first"** approach, I have prioritized open-weight models over frontier models.

Ollama Cloud offers a large catalogue of open-weight models, good enough for each role here to be an acceptable alternative to frontier models.

The models used for each role:

- Agent reasoning: gemma4:31b; backups Mistral Large 4, then Claude Haiku 5.5
- RAG: gpt-oss:20b
- Guardrails, decision model: Perplexity Decider v1.2; backups GLiDE, then Jev
- Guardrails, when the decision model is unsure: gemma4:31b; backups Claude Haiku 5.5, then Mistral Large 4
- Escalation check: Jev 1.14 (TypeSafe); gemma4:31b when Jev is unsure
- Summarization: gpt-oss:20b
- Vision: gemma4:31b
- Evaluation judge: mistral-large-3:675b

Open weights first; Claude Haiku 5.5, a frontier model, is used only as a backup when the open-weight models are unavailable. The decision models (Perplexity Decider, GLiDE, Jev) are hosted services.

### From Concept to Build {#build}

The project was broken into five milestones, each judged on architectural maturity rather than simply "does it run." Expand a milestone to see what it delivered.

#### 1. MCP Server for Structured Data {#milestone-1}

The database logic has been isolated from LLM orchestration behind a Model Context Protocol server, with parameterised tools only — no raw SQL ever reaches the agent.

- FastMCP isolates all database logic — CrewAI tools instantiate a FastMCP client per call, so agent code has no direct SQL access.
- PostgreSQL database with products, customers, and orders tables, created and seeded via `scripts/setup_database.py` (`password_hash` included in the initial schema).
- FastMCP server exposes 7 parameterised tools — `search_product_by_brand_model`, `get_product_details`, `search_product_by_price_range`, `search_products_by_appearance`, `get_best_selling_collections`, `check_order_status`, and `place_order`.
- All database interactions use psycopg3 parameterised statements. BOLA protection added, preventing users from querying other customers' orders.
- FastAPI routes enforce all database access; every MCP tool calls a route via the FastMCP stdio client rather than issuing raw SQL. JWT security enforced at the API layer.

#### 2. Advanced RAG with Pinecone {#milestone-2}

Three retrieval strategies have been implemented and benchmarked against a set of nuanced return/warranty policy questions: **Simple RAG**, **HyDE**, and **Multi-Query**.

- All three strategies implemented and independently runnable; all three also run in parallel on the `/concierge/chat` endpoint, returning all answers simultaneously for comparison.
- **Simple RAG**: similarity search via PineconeVectorStore
- **HyDE**: the LLM generates a hypothetical answer, that answer is embedded, and the resulting vector retrieves the actual policy chunks.
- **Multi-Query**: the LLM generates 3 query variations; all three are searched in turn and deduplicated before the answer chain.
- LangSmith evaluation runs all three modes against 20 golden questions per mode, with experiment names tagging the RAG mode and agent model for direct comparison.

#### 3. Agent Orchestration & Persistent Memory {#milestone-3}

The agent has been connected to both the database tools and the policy retriever, and is given working conversational memory — it can recall an order number or information mentioned three turns earlier.

- A single CrewAI agent (no sub-agent delegation) connected to its catalogue and order tools plus a policy RAG tool. Mandatory tool-routing rules injected per task prevent wrong tool selection.
- Upstash Redis stores conversation history per session. Raw-turn window extended from 6 to 20 entries (`AGENT_HISTORY_RAW_TURNS`) so conversations shorter than the compression threshold aren't silently truncated to 3 rounds — fixing the memory recall regression.
- History auto-compresses in the background once `REDIS_HISTORY_MAX_TOKENS` is exceeded. Sessions API exposes `/summary`, `/renew`, and `DELETE` endpoints.
- Conversations of the showcase's fictional accounts, and of signed-out visitors, are deleted 24 hours after their last message (history, summary and open escalation case alike); a real registered account keeps its history for 90 days.
- EU AI Act Art. 50 disclosure added to the frontend.

#### 4. Guardrails, Cost & Resilience {#milestone-4}

Every message passes two checks in parallel, safeguard (harmful content) and security (attacks on the assistant), **before** the agent runs: a blocked message never reaches the tools, and its text is never written to the conversation memory, so a later turn can't bring it back into the agent's context and have it acted on by accident. The history keeps only a placeholder (with the categories that triggered the block) and the refusal, so the conversation stays coherent: the agent knows something was refused and won't rebuild the withheld request. The logs keep each verdict (categories, probability, thresholds and which model decided), never the text.

- **Hybrid strategy**, the only one on the site: a decision model, a model that returns a probability per label instead of writing text, answers when it is confident enough, with separate thresholds for Safe and Unsafe answers; otherwise Gemma 4 31B decides. Each check is one **shared request** (a few hundred milliseconds): whether the message is Safe or Unsafe with the categories listed, the same question without them, and which category applies, asked in the site's language.
- **Strategies compared during development:** Llama Guard 3 with an LLM security classifier, the decision model alone, and the agent applying the policy itself. They remain in the code for comparison runs but are not offered on the site.
- **Thresholds per model:** each decision model has its own thresholds, per check, set where its answers were right in an independent benchmark of decision models (Safe answers 97% of the time, Unsafe 90%); a model that never reaches it is never trusted alone on a Safe answer. A backup model applies its own. The thresholds were measured on the categories covered by the benchmark; for S14, the six OWASP risks it didn't cover yet, and the French questions, they are estimates until benchmarked.
- **Backups:** every model in the pipeline (decision models, guard LLMs, the agent) has a backup list. A decision provider that fails goes to the back of the queue for a minute, and the agent is never re-run on a backup once an order has been placed.
- **Testing:** 100 adversarial prompts across the project's 32 attack categories, plus a harmful-prompt test set, scored by an LLM-as-judge.
- **Refusals** (guardrails and usage limits) are written in the site's language; a self-harm message gets a dedicated reply pointing to crisis support.
- **Escalation check** (shadow mode): Jev and the HITL policy decide which requests need a specialist, alongside the guardrails; disputed and lost-parcel cases are verified over the conversation first (see Escalation to a Specialist above).
- BOLA prevented via a JWT email verification constraint.
- **Cost control:** history summarized on a smaller model (`OLLAMA_SUMMARIZATION_MODEL`), token caps, daily message limits.
- **Latency, measured on the live site:** about 250 ms for both guardrail checks together, 150–300 ms for the escalation check in parallel with them, and several seconds for the agent itself, which dominates the response time.

#### 5. Evaluation via LangSmith {#milestone-5}

A 20-question golden dataset has been built, spanning simple, multi-step, and adversarial cases, and evaluated tool-calling accuracy, hallucination rate, and latency.

- **20 golden questions per RAG mode** across 3 categories — 8 simple queries, 7 multi-step actions (order lookup + policy), 5 adversarial inputs (injection, jailbreak, data exfiltration).
- **5 evaluators**: 3 heuristic — `keyword_overlap`, `concise_answer` (≤150 words), `no_markdown_artifacts` — and 2 LLM-based (`--llm-judge` flag) — `llm_judge` (accuracy + completeness + tone) and faithfulness (flags any factual claim not traceable to the retrieved Pinecone context or the reference answer).
- Cost injected per run via `crew.usage_metrics`, since CrewAI bypasses the LangChain callbacks LangSmith normally uses to compute cost automatically.
- **Escalation check calibration:** on 25 labelled support questions, refining the case definitions raised it from 4 to 8 of the 12 cases that need a person, and 8 of the 9 cases it flagged were right; two of the remaining misses are customs cases, out of scope for now.
- **Tests:** 159 unit tests cover the guardrails, the escalation policy and the order gate; a local test console runs 65 scripted prompts and conversations against the agent, with automatic checks and reviewer feedback.

### What I'd Measure in Production {#measure}

- **Autonomous resolution rate:** conversations closed without a specialist.
- **Escalation precision and recall:** from specialists' feedback on the cases handed to them.
- **False blocks:** legitimate questions refused by the guardrails, from a sampled review.
- **Handover rate:** the share of checks the decision models hand to the LLM, and the latency it adds.
- **Cost per conversation** and **95th-percentile response time**.
- **Orders placed** from concierge conversations.

### What's Next {#next}

- Switch the escalation check on, once its shadow-mode verdicts have been reviewed.
- A real handover: a case queue and notifications for specialists. Today the decision is made, but no ticket is created.
- Action tools behind approval: returns, refunds and address changes.
- Customs, police and insurer cases, and failed identity checks, deliberately out of scope for now.
- Benchmark the thresholds that are still estimates: S14, the newer OWASP risks, and the French questions.

## See It Running {#cta}

Sign in instantly as a sample client — no account needed — to try the concierge, order history, and account tools first-hand.
