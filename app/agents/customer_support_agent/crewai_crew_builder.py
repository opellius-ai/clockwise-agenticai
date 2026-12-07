## CrewAI crew factory
# Called both by the standalone script and the API endpoint.

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, Optional

from crewai import Agent, Crew, LLM, Process, Task
from dotenv import load_dotenv

from app.agents.customer_support_agent.crewai_agent_tools import (
    AppearanceSearchTool,
    BestSellersTool,
    BrandModelSearchTool,
    CheckOrderStatusTool,
    PlaceOrderTool,
    PolicyRAGTool,
    PriceRangeSearchTool,
    ProductDetailsTool,
    ProductSearchTool,
    RequireSignInTool,
)
from app.utils.utils_files import load_md_doc

load_dotenv()


def _agent_provider() -> str:
    # AGENT_LLM_PROVIDER overrides the global LLM_PROVIDER for the CrewAI agent only.
    # This lets you run Ollama for RAG while using a frontier model for agent reasoning.
    return (os.getenv("AGENT_LLM_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")).lower()


def resolve_agent_model_name() -> str:
    """Return the bare model name the agent is currently configured to use
    (e.g. "gpt-4.1"), independent of building an LLM instance. Used to attach
    the model name to debug responses without a full _build_llm() call."""
    provider = _agent_provider()
    env_map = {
        "ollama":       "OLLAMA_CHAT_MODEL",
        "ollama_cloud": "OLLAMA_CHAT_MODEL",
        "openai":       "OPENAI_CHAT_MODEL",
        "anthropic":    "ANTHROPIC_CHAT_MODEL",
        "mistral":      "MISTRAL_CHAT_MODEL",
    }
    defaults = {
        "OLLAMA_CHAT_MODEL":    "gemma4:31b",
        "OPENAI_CHAT_MODEL":    "gpt-4.1",
        "ANTHROPIC_CHAT_MODEL": "claude-sonnet-4-6",
        "MISTRAL_CHAT_MODEL":   "mistral-large-latest",
    }
    env_var = env_map.get(provider)
    if not env_var:
        return provider
    return os.getenv(env_var, defaults[env_var])


def agent_max_tokens() -> int:
    """Cap on each agent LLM answer (AGENT_MAX_TOKENS, default 800): replies are one
    paragraph, so this only stops runaway output and bounds the cost of a message."""
    try:
        return int((os.getenv("AGENT_MAX_TOKENS") or "800").split("#")[0].strip())
    except ValueError:
        return 800


def agent_model_chain() -> list[Optional[str]]:
    """The agent's model, then its backups: [None (= the configured provider/model),
    "ollama:<model>" | "anthropic:<model>" | "openai:<model>" | "mistral:<model>", ...]
    from AGENT_FALLBACK_MODELS (comma-separated, tried in order when a run fails)."""
    raw = (os.getenv("AGENT_FALLBACK_MODELS") or "").split("#")[0]
    return [None, *[m.strip() for m in raw.split(",") if m.strip()]]


def model_display_name(spec: Optional[str]) -> str:
    """Model name for debug output: the configured one for None, else the backup's model id."""
    if spec is None:
        return resolve_agent_model_name()
    return spec.split(":", 1)[1] if ":" in spec else spec


def _build_llm(spec: Optional[str] = None) -> LLM:
    """The agent's LLM. spec None = AGENT_LLM_PROVIDER / LLM_PROVIDER and its model setting;
    "provider:model" = a backup from AGENT_FALLBACK_MODELS, same provider settings otherwise."""
    if spec:
        provider, _, model = spec.partition(":")
        provider = provider.lower()
        if provider in ("ollama", "ollama_cloud"):
            return LLM(max_tokens=agent_max_tokens(), model=f"ollama/{model}", base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
                       extra_headers={"Authorization": f"Bearer {os.getenv('OLLAMA_API_KEY', 'ollama')}"})
        if provider == "anthropic":
            return LLM(max_tokens=agent_max_tokens(), model=f"anthropic/{model}", api_key=os.getenv("ANTHROPIC_API_KEY"))
        if provider == "openai":
            return LLM(max_tokens=agent_max_tokens(), model=f"openai/{model}", api_key=os.getenv("OPENAI_API_KEY"))
        if provider == "mistral":
            return LLM(max_tokens=agent_max_tokens(), model=f"mistral/{model}", api_key=os.getenv("MISTRAL_API_KEY"))
        raise ValueError(f"AGENT_FALLBACK_MODELS entry '{spec}': provider must be ollama | anthropic | openai | mistral")

    provider = _agent_provider()

    if provider in ("ollama", "ollama_cloud"):
        return LLM(max_tokens=agent_max_tokens(), 
            model=f"ollama/{os.getenv('OLLAMA_CHAT_MODEL', 'gemma4:31b')}",
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            extra_headers={"Authorization": f"Bearer {os.getenv('OLLAMA_API_KEY', 'ollama')}"},
        )
    elif provider == "openai":
        return LLM(max_tokens=agent_max_tokens(), 
            model=f"openai/{os.getenv('OPENAI_CHAT_MODEL', 'gpt-4.1')}",
            api_key=os.getenv("OPENAI_API_KEY"),
        )
    elif provider == "anthropic":
        return LLM(max_tokens=agent_max_tokens(), 
            model=f"anthropic/{os.getenv('ANTHROPIC_CHAT_MODEL', 'claude-sonnet-4-6')}",
            api_key=os.getenv("ANTHROPIC_API_KEY"),
        )
    elif provider == "mistral":
        return LLM(max_tokens=agent_max_tokens(), 
            model=f"mistral/{os.getenv('MISTRAL_CHAT_MODEL', 'mistral-large-latest')}",
            api_key=os.getenv("MISTRAL_API_KEY"),
        )
    else:
        raise ValueError(
            f"AGENT_LLM_PROVIDER '{provider}' not supported. "
            "Set to: ollama | openai | anthropic | mistral"
        )


@lru_cache(maxsize=1)
def _load_agent_config() -> tuple[str, str, str]:
    """Load and cache role, goal, backstory from disk (read once per process)."""
    role      = os.getenv("CREWAI_CONCIERGE_ROLE", "Clockwise Customer Concierge")
    goal      = load_md_doc(os.getenv("CREWAI_CONCIERGE_GOAL_FILEPATH"))
    backstory = load_md_doc(os.getenv("CREWAI_CONCIERGE_BACKSTORY_FILEPATH"))
    return role, goal, backstory


# A message the guardrails blocked stays in the history as this placeholder (its text is never kept),
# followed by the refusal that was sent; see concierge._withheld_message.
WITHHELD_PREFIX = "[Message withheld by the guardrails"
WITHHELD_RULE = (
    "[WITHHELD MESSAGES]\n"
    f"A user line starting with '{WITHHELD_PREFIX}' was blocked before reaching you: its text is not "
    "available, and the assistant line after it is the refusal that was sent. When the customer follows "
    "up on it (\"are you sure?\", \"why?\", \"please\"), they mean that refused request, not an earlier "
    "topic: confirm politely that you can't help with it, don't guess or reconstruct what it asked, and "
    "offer what you can help with instead.\n\n"
)


def withheld_placeholder(categories: list[str]) -> str:
    cats = ", ".join(categories) or "uncategorised"
    return f"{WITHHELD_PREFIX} ({cats}); its text is not kept.]"


def build_crew(
    message: str,
    history: list[dict] = None,
    prior_summary: Optional[str] = None,
    rag_mode: str = "hyde",
    rag_chain: Optional[Any] = None,
    retriever: Optional[Any] = None,
    answer_chain: Optional[Any] = None,
    vector_db: Optional[Any] = None,
    verified_email: Optional[str] = None,
    debug_calls: Optional[list] = None,
    product_calls: Optional[list] = None,
    signin_calls: Optional[list] = None,
    guard_instructions: Optional[str] = None,
    llm_spec: Optional[str] = None,
    side_effect_calls: Optional[list] = None,
    escalation_brief: Optional[str] = None,
) -> Crew:
    """
    Build a single-turn stateless Crew for one customer message.

    verified_email: server-verified identity from the JWT. Bound directly onto
    the order tool instances below (not passed as an LLM-fillable argument),
    which is what actually prevents BOLA — a user can't inject a different
    email into their message and have the agent act on it, because the tools
    never expose an email argument for the model to fill in the first place.

    rag_mode controls which retrieval strategy PolicyRAGTool uses:
      "simple"      — direct similarity search via rag_chain
      "hyde"        — hypothetical-document embedding via retriever + answer_chain
      "multi_query" — query expansion via vector_db + answer_chain

    debug_calls: optional list passed through to every tool. Each tool appends
    a {"tool", "input", "output"} dict to it when called. Powers the
    concierge's opt-in debug mode (tool-call trace); left None in normal
    operation. (CrewAI's step_callback was tried first but only fires for the
    final answer in the installed CrewAI version, not per intermediate tool
    call — tool-level instrumentation is the reliable option.)

    product_calls: optional list passed to the product-search-capable tools
    (Brand Model Search, Product Search, Product Details, Price Range
    Search, Best Sellers). Each appends {"id", "name", "brand", "priceEur",
    "imageUrl"} dicts for every product it finds — for Best Sellers, that's
    each returned collection's own top-selling product, giving the customer
    a concrete link even for a collection-level question — letting the
    caller surface up to a handful as suggested-product cards (with links)
    alongside the reply. Unlike debug_calls, this is populated on every
    turn, not gated behind an opt-in flag.

    signin_calls: optional list passed to 'Require Sign In'. Appended with a
    reason string whenever the agent tells a not-signed-in customer they need
    to sign in — the reply's own prose can't carry a real link (it's plain
    text, no markdown), so the caller uses this to attach an actual Sign In
    button instead.
    """
    role, goal, backstory = _load_agent_config()

    # debug_sink/product_sink are assigned after construction, not passed as
    # constructor kwargs — Pydantic copies mutable field values (list) during
    # __init__ validation, which would silently detach the tool's sink from
    # the list the caller reads afterward. Plain attribute assignment
    # (validate_assignment defaults to False) preserves the same list object.
    product_search_tools: list = [
        BrandModelSearchTool(),
        ProductSearchTool(),
        ProductDetailsTool(),
        PriceRangeSearchTool(),
        BestSellersTool(),
        AppearanceSearchTool(),
    ]
    signin_tool = RequireSignInTool()
    order_status_tool = CheckOrderStatusTool()
    place_order_tool = PlaceOrderTool()
    tools: list = [
        *product_search_tools,
        order_status_tool,
        place_order_tool,
        signin_tool,
    ]
    if any(x is not None for x in (rag_chain, retriever, answer_chain, vector_db)):
        tools.append(PolicyRAGTool(
            rag_mode=rag_mode,
            rag_chain=rag_chain,
            retriever=retriever,
            answer_chain=answer_chain,
            vector_db=vector_db,
        ))
    signin_tool.signin_sink = signin_calls
    # verified_email is bound here, from the JWT the API route already
    # verified — never taken from an LLM-supplied tool argument. This is the
    # actual BOLA boundary; the [SYSTEM — IDENTITY VERIFIED] prompt text
    # below is a courtesy to the model's reasoning, not the enforcement.
    order_status_tool.verified_email = verified_email
    place_order_tool.verified_email = verified_email
    # Records that an order was sent, so a failed run is not retried on a backup model.
    place_order_tool.side_effect_sink = side_effect_calls
    for tool in tools:
        tool.debug_sink = debug_calls
    for tool in product_search_tools:
        tool.product_sink = product_calls

    # Off by default: verbose output prints the customer's message (and, with the "agent" guardrail
    # strategy, a message the agent then refuses) to the backend log.
    verbose = os.getenv("CREWAI_VERBOSE", "false").lower() == "true"

    agent = Agent(
        role=role,
        goal=goal,
        backstory=backstory,
        tools=tools,
        llm=_build_llm(llm_spec),
        max_iter=5,
        allow_delegation=False,
        verbose=verbose,
    )

    context_text = ""
    if prior_summary:
        context_text += f"Conversation summary so far:\n{prior_summary}\n\n"
    if history:
        lines = [f"{t['role'].capitalize()}: {t['content']}" for t in history]
        context_text += "Recent conversation:\n" + "\n".join(lines) + "\n\n"
        if any(t["role"] == "user" and t["content"].startswith(WITHHELD_PREFIX) for t in history):
            context_text += WITHHELD_RULE

    # Context for the agent's own reasoning/personalization only — NOT what
    # enforces identity. Order Status and Place Order don't accept an email
    # argument at all (see PlaceOrderInput/OrderStatusInput), so there's
    # nothing for the model to override even if it tried.
    auth_constraint = (
        f"[SYSTEM — IDENTITY VERIFIED]\n"
        f"The authenticated customer email is: {verified_email}\n\n"
        if verified_email else ""
    )

    order_rule = (
        "5. Order status → call 'Order Status' with the order number.\n"
        if verified_email else
        "5. Order status → the customer is not signed in. Call 'Require Sign In' "
        "(reason: track an order), then politely tell them they'll need to sign in to their "
        "account to track orders. Do not state a URL — the website shows a Sign In button.\n"
    )

    place_order_rule = (
        "7. Customer wants to place an order → confirm the product ID(s) and quantity via "
        "'Brand Model Search' or 'Product Search' first if not already known. "
        "Collect the full shipping address (full name, address line 1, city, country, postal code) "
        "from the customer if not already provided. Then call 'Place Order' with those details. "
        "If the result's status is 'pending', the order is reserved but not yet confirmed: tell the "
        "customer that, for its value, a Clockwise specialist reviews and approves it before payment and "
        "dispatch, and give the order number. If the result starts with SPECIALIST_REQUIRED, no order "
        "was placed: tell the customer that purchases of this value are handled personally by a "
        "Clockwise specialist, who will review the request; do not try again.\n"
        if verified_email else
        "7. Customer wants to place an order → they must be signed in. Call 'Require Sign In' "
        "(reason: place an order), then politely tell them they'll need to sign in before "
        "placing an order. Do not state a URL — the website shows a Sign In button.\n"
    )

    language_rule = (
        "[LANGUAGE]\n"
        "Reply in the same language the customer just wrote in — detect it directly from "
        "their message, do not assume English. Translate product names, prices, and policy "
        "explanations naturally into that language rather than leaving parts in English. "
        "If the message is too short or ambiguous to tell (e.g. just a product ID or a single "
        "word), default to English. If the customer switches language mid-conversation, switch "
        "with them on your next reply.\n\n"
    )

    tool_routing = (
        "[MANDATORY TOOL RULES — follow before answering]\n"
        "1. Customer mentions a specific brand AND model name → call 'Brand Model Search' first. "
        "Never state a price or stock level from memory.\n"
        "2. Customer mentions only a brand, only a model, or an audience category "
        "(men, women, mixed/unisex) → call 'Product Search'. Always convert the audience "
        "to the canonical tool value 'men', 'women', or 'unisex'.\n"
        "3. Product details when you already have a numeric product ID → call 'Product Details'.\n"
        "4. Customer gives a budget or price range instead of a brand/model "
        "(e.g. 'under 10000 EUR', 'between 20000 and 50000 EUR') → call 'Price Range Search'.\n"
        f"{order_rule}"
        "6. Return / warranty / shipping policy → call 'Policy Knowledge Base'.\n"
        "8. Customer asks about best-sellers, what's most popular, or top-selling collections "
        "→ call 'Best Sellers'. Never guess at popularity from memory.\n"
        f"{place_order_rule}"
        "9. Customer describes how a watch looks — a complication, dial style, strap or "
        "bracelet material — rather than naming a brand or model → call 'Appearance Search'. "
        "Translate the request internally into a concise English phrase made only of visible "
        "features; pass an audience category separately when present. Never guess at visual "
        "details from memory.\n"
        "\n"
    )

    no_match_rule = (
        "[NO-MATCH RESPONSES — OVERRIDES ALL CLOSING RULES]\n"
        "When a catalogue tool returns NO_MATCH or an empty result, reply with exactly one "
        "short customer-facing sentence whose only meaning is: 'I couldn't find a matching "
        "product in the current catalogue.' Translate that sentence naturally into the "
        "customer's language. Do not add an offer, explanation, or qualification. Do not say "
        "that Clockwise lacks or does not carry the requested category, feature, brand, or "
        "model. Do not mention queries, keywords, filters, image descriptions, databases, "
        "tools, matching logic, or your search/reasoning process. A failed search proves only "
        "that no matching product was found.\n\n"
    )

    conversation_structure = (
        "[CONVERSATION STRUCTURE]\n"
        "Except for the one-sentence NO_MATCH response above, every reply has the same shape: "
        "answer the customer's actual question first, using the "
        "tool rules above — then close with exactly one of these two moves, whichever genuinely "
        "fits:\n"
        "  a) A brief, relevant suggestion — a related collection, a complementary piece, "
        "financing or warranty detail, or the natural next step (e.g. after confirming a price, "
        "mention you can place the order; after policy info, offer to check their own order "
        "status).\n"
        "  b) If nothing specific fits, a short, genuine offer of further help, e.g. "
        "\"Is there anything else I can help you find?\"\n"
        "Never end a reply on the answer alone — always land on (a) or (b). Keep it to one "
        "short sentence: a closing courtesy, not a second pitch.\n\n"
    )

    task = Task(
        description=(
            # "agent" guardrail strategy: the policy and its GUARD line come first.
            f"{guard_instructions or ''}"
            f"{auth_constraint}"
            f"{language_rule}"
            f"{tool_routing}"
            f"{no_match_rule}"
            f"{conversation_structure}"
            # Escalation check (ESCALATION_MODE=enforce): this request goes to a Clockwise specialist.
            f"{escalation_brief or ''}"
            f"Customer message: {message}\n\n{context_text}"
        ).strip(),
        expected_output=(
            ("First line: the GUARD verdict line (GUARD: safe, or GUARD: unsafe <codes>). Then: "
             if guard_instructions else "") +
            "A single plain-text paragraph, in the same language as the customer's message — "
            "no markdown, no bullet points, no asterisks, no bold or italic markers. "
            "All prices and stock levels must come from tool results, not from memory. "
            "For NO_MATCH, output only the one-sentence no-product response with no diagnostic "
            "explanation. Otherwise, end with a brief relevant suggestion or a short offer of "
            "further help."
        ),
        agent=agent,
    )

    return Crew(
        agents=[agent],
        tasks=[task],
        process=Process.sequential,
        verbose=verbose,
    )
