## Tools classes that can be used by the agent
# Calls the MCP Server: get_product_details, check_order_status, place_order, search_product_by_brand_model

from __future__ import annotations

import asyncio
import functools
import time
import json
import os
import sys
from pathlib import Path
from typing import Any, Literal, Optional, Type

import psycopg
from crewai.tools import BaseTool
from psycopg.rows import dict_row
from pydantic import BaseModel, Field


NO_MATCH = "NO_MATCH"


def _traced(run_method):
    """Wrap a tool's _run so that, when debug_sink is set, every call records
    {"tool", "input", "output", "duration_ms"} into it. Powers the concierge's
    opt-in debug mode. No-op (besides the dict build) when debug_sink is None."""
    @functools.wraps(run_method)
    def wrapper(self, *args, **kwargs):
        start = time.perf_counter()
        result = run_method(self, *args, **kwargs)
        if self.debug_sink is not None:
            self.debug_sink.append({"tool": self.name, "input": kwargs, "output": result,
                                    "duration_ms": int((time.perf_counter() - start) * 1000)})
        return result
    return wrapper


def _extract_products_from_mcp_result(result: Any) -> list[dict]:
    """Parse an MCP CallToolResult's text content into a list of full Product
    dicts. The MCP product tools return Product.tojson() (a single object) or
    a list of them, JSON-encoded in content[0].text."""
    try:
        data = json.loads(result.content[0].text)
    except Exception:
        return []
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    return []


def _mcp_text(result: Any) -> str:
    """Return only a tool's payload text, never the MCP transport wrapper."""
    try:
        return str(result.content[0].text).strip()
    except Exception:
        return "" if result is None else str(result).strip()


def _is_no_match_result(result: Any) -> bool:
    return result is None or result == [] or _mcp_text(result) == NO_MATCH


def _to_suggested_product(d: dict) -> Optional[dict]:
    """Narrow a full Product dict down to the fields the concierge's
    suggested-product cards need (image, name, brand, price, link)."""
    try:
        return {
            "id": str(d["id"]),
            "name": d["name"],
            "brand": d["brand"],
            "priceEur": float(d["priceEur"]),
            "imageUrl": d["imageUrl"],
        }
    except (KeyError, TypeError, ValueError):
        return None

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.utils.product_images import brand_image_url
from fastmcp import Client
from fastmcp.client.transports.stdio import PythonStdioTransport

SERVER_PATH = PROJECT_ROOT / "app" / "mcp" / "server" / "mcp_server.py"


def _clean_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"
    return env


async def _call_mcp(function_name: str, params: dict):
    transport = PythonStdioTransport(
        script_path=SERVER_PATH,
        cwd=str(PROJECT_ROOT),
        env=_clean_env(),
        python_cmd=sys.executable,
    )
    async with Client(transport) as client:
        await client.ping()
        return await client.call_tool(function_name, params)


# ── Input schemas ─────────────────────────────────────────────────────────────

class ProductSearchInput(BaseModel):
    brand: Optional[str] = Field(
        None,
        description="Brand name to search for, e.g. 'Beaumont & Cie', 'Vertholt Genève', 'Northgate Horlogerie'.",
    )
    model: Optional[str] = Field(
        None,
        description="Model name to search for, e.g. 'Nocturne Classic', 'Obsidian Diver'.",
    )
    gender: Optional[Literal["men", "women", "unisex"]] = Field(
        None,
        description=(
            "Canonical catalogue audience. Translate men's requests to 'men', "
            "women's requests to 'women', and mixed, mixte, gender-neutral, or "
            "unisex requests to 'unisex'."
        ),
    )


class ProductDetailsInput(BaseModel):
    product_id: int = Field(
        ...,
        description=(
            "Numeric product ID from the Clockwise catalogue. "
            "Retrieve it from the URL or the customer's order history."
        ),
    )


class RequireSignInInput(BaseModel):
    reason: str = Field(
        ...,
        description="Brief reason sign-in is needed, e.g. 'track an order', 'place an order'.",
    )


class OrderStatusInput(BaseModel):
    # No email field: the customer's email is bound server-side to the tool
    # instance (CheckOrderStatusTool.verified_email), never taken from the
    # LLM's own tool-call arguments — a prompt instruction to "use the
    # verified email" is not a code-level guarantee against prompt injection,
    # the binding is.
    order_number: str = Field(
        ...,
        description="Clockwise order number, e.g. CW-EU-2025-000042.",
    )


class BrandModelSearchInput(BaseModel):
    brand: str = Field(
        ...,
        description="Brand name, e.g. 'Château Solane', 'Sévigné Chronométrie', 'Reinholt Genève'.",
    )
    model: str = Field(
        ...,
        description="Model name, e.g. 'Riviera Automatic', 'Crownline Date', 'Obsidian Diver'.",
    )


class PriceRangeSearchInput(BaseModel):
    min_price: Optional[float] = Field(
        None,
        description="Minimum price in EUR (inclusive). Omit if the customer only gave a maximum.",
    )
    max_price: Optional[float] = Field(
        None,
        description="Maximum price in EUR (inclusive). Omit if the customer only gave a minimum.",
    )


class AppearanceSearchInput(BaseModel):
    query: str = Field(
        ...,
        description=(
            "A concise English phrase containing only observable watch features. "
            "Translate the customer's wording into English and remove conversational "
            "phrases before calling the tool, e.g. 'blue sunray dial leather strap', "
            "'moonphase', or 'skeletonized dial'."
        ),
    )
    gender: Optional[Literal["men", "women", "unisex"]] = Field(
        None,
        description=(
            "Optional canonical audience filter: 'men', 'women', or 'unisex'. "
            "Use 'unisex' for mixed, mixte, gender-neutral, or unisex requests."
        ),
    )


class BestSellersInput(BaseModel):
    limit: int = Field(
        5,
        description="How many top-selling collections to return. Defaults to 5.",
    )


class PolicyRAGInput(BaseModel):
    question: str = Field(
        ...,
        description="The customer's policy question about returns, warranty, or shipping.",
    )


class OrderItemInput(BaseModel):
    productId: str = Field(
        ...,
        description="Numeric product ID from the Clockwise catalogue (e.g. '42').",
    )
    quantity: int = Field(
        ...,
        ge=1,
        description="Number of units to order. Must be at least 1.",
    )


class PlaceOrderInput(BaseModel):
    # No email field: bound server-side to the tool instance
    # (PlaceOrderTool.verified_email) — see OrderStatusInput above.
    fullName: str = Field(..., description="Customer's full name for shipping label.")
    addressLine1: str = Field(..., description="Street address, house number.")
    addressLine2: Optional[str] = Field(None, description="Apartment, suite, floor (optional).")
    city: str = Field(..., description="City.")
    country: str = Field(..., description="Country (e.g. 'France', 'Germany').")
    postalCode: str = Field(..., description="Postal / ZIP code.")
    phone: Optional[str] = Field(None, description="Contact phone number (optional).")
    items: list[OrderItemInput] = Field(
        ...,
        description="One entry per product: productId and quantity.",
    )
    notes: Optional[str] = Field(None, description="Optional delivery notes.")


# ── DB helper (direct query — no MCP subprocess overhead for simple SELECTs) ──

def _db_conn_params() -> dict:
    params: dict = {
        "host":            os.getenv("POSTGRES_HOST", "localhost"),
        "port":            int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname":          os.getenv("POSTGRES_DB", "clockwise"),
        "user":            os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
        "row_factory":     dict_row,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


# ── Tools ─────────────────────────────────────────────────────────────────────

class ProductSearchTool(BaseTool):
    name: str = "Product Search"
    description: str = (
        "Searches the Clockwise catalogue by brand name, model name, audience "
        "category (men, women, or unisex/mixed), or a combination. "
        "Returns matching products with their ID, price, SKU, and stock status. "
        "Always use this FIRST when a customer asks about a product by name — "
        "do NOT guess prices or availability from memory."
    )
    args_schema: Type[BaseModel] = ProductSearchInput
    debug_sink: Optional[list] = None
    product_sink: Optional[list] = None

    @_traced
    def _run(
        self,
        brand: Optional[str] = None,
        model: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> str:
        if not brand and not model and not gender:
            return "Please provide a brand, model, or audience category to search."
        try:
            clauses, params = [], []
            if brand:
                clauses.append("brand ILIKE %s")
                params.append(f"%{brand}%")
            if model:
                clauses.append("model ILIKE %s")
                params.append(f"%{model}%")
            if gender:
                clauses.append("gender = %s")
                params.append(gender)

            where = " AND ".join(clauses)
            with psycopg.connect(**_db_conn_params()) as conn:
                rows = conn.execute(
                    f"""
                    SELECT product_id, brand, model, sku, price_eur, image_url,
                           stock_quantity, water_resistance_m, movement_type, gender
                    FROM clockwise.products
                    WHERE {where}
                    ORDER BY brand, model
                    LIMIT 5
                    """,
                    params,
                ).fetchall()

            if not rows:
                return NO_MATCH

            if self.product_sink is not None:
                for r in rows:
                    self.product_sink.append({
                        "id": str(r["product_id"]),
                        "name": r["model"],
                        "brand": r["brand"],
                        "priceEur": float(r["price_eur"]),
                        "imageUrl": r["image_url"] or brand_image_url(r["brand"]),
                    })

            lines = []
            for r in rows:
                stock = "In stock" if r["stock_quantity"] > 0 else "Out of stock"
                lines.append(
                    f"[ID {r['product_id']}] {r['brand']} {r['model']} — "
                    f"€{r['price_eur']:,.2f} — {stock} ({r['stock_quantity']} units) — "
                    f"SKU: {r['sku']} — {r['movement_type']} — "
                    f"Water resistance: {r['water_resistance_m']}m — "
                    f"Audience: {r['gender']}"
                )
            return "\n".join(lines)
        except Exception as exc:
            return f"Product search failed: {exc}"


class PolicyRAGTool(BaseTool):
    name: str = "Policy Knowledge Base"
    description: str = (
        "Answers questions about Clockwise return policy, warranty terms, and shipping rules "
        "by searching the knowledge base. Use this for any policy-related question."
    )
    args_schema: Type[BaseModel] = PolicyRAGInput

    rag_mode: str = "hyde"           # "simple" | "hyde" | "multi_query"
    rag_chain: Optional[Any] = None  # required for simple
    retriever: Optional[Any] = None  # required for hyde
    answer_chain: Optional[Any] = None  # required for hyde + multi_query
    vector_db: Optional[Any] = None  # required for multi_query
    debug_sink: Optional[list] = None

    model_config = {"arbitrary_types_allowed": True}

    @_traced
    def _run(self, question: str) -> str:
        try:
            if self.rag_mode == "simple":
                from app.vectorstore.retrieval.simple_rag import ask_question
                return ask_question(question=question, rag_chain=self.rag_chain, show_sources=False)
            elif self.rag_mode == "multi_query":
                from app.vectorstore.retrieval.multi_query import ask_question_multi_query
                return ask_question_multi_query(
                    question=question,
                    vector_db=self.vector_db,
                    answer_chain=self.answer_chain,
                    show_sources=False,
                )
            else:  # default: hyde
                from app.vectorstore.retrieval.hyde import ask_question_hyde
                return ask_question_hyde(
                    question=question,
                    retriever=self.retriever,
                    answer_chain=self.answer_chain,
                    show_sources=False,
                )
        except Exception as exc:
            return f"Policy knowledge base is temporarily unavailable: {exc}"


class ProductDetailsTool(BaseTool):
    name: str = "Product Details"
    description: str = (
        "Returns the full catalogue entry for a Clockwise product given its numeric ID: "
        "brand, model, SKU, price, stock status, water resistance, and movement type. "
        "Use this only when you already have the product_id (e.g. from a prior search or an order). "
        "If you only have a name, use Product Search first."
    )
    args_schema: Type[BaseModel] = ProductDetailsInput
    debug_sink: Optional[list] = None
    product_sink: Optional[list] = None

    @_traced
    def _run(self, product_id: int) -> str:
        try:
            result = asyncio.run(_call_mcp("get_product_details", {"product_id": product_id}))
            if _is_no_match_result(result):
                return NO_MATCH
            if self.product_sink is not None:
                for p in _extract_products_from_mcp_result(result):
                    sp = _to_suggested_product(p)
                    if sp:
                        self.product_sink.append(sp)
            return _mcp_text(result)
        except Exception as exc:
            return f"Could not retrieve product details: {exc}"


class BrandModelSearchTool(BaseTool):
    name: str = "Brand Model Search"
    description: str = (
        "Searches the Clockwise catalogue by brand name AND model name together. "
        "Returns full product details: price, stock, SKU, movement, water resistance, "
        "warranty, description, and shipping estimate. "
        "Use this when the customer mentions a specific brand AND model "
        "(e.g. 'Château Solane Riviera Automatic', 'Reinholt Genève Crownline Date'). "
        "Never state a price or stock level without calling this tool first."
    )
    args_schema: Type[BaseModel] = BrandModelSearchInput
    debug_sink: Optional[list] = None
    product_sink: Optional[list] = None

    @_traced
    def _run(self, brand: str, model: str) -> str:
        try:
            result = asyncio.run(
                _call_mcp("search_product_by_brand_model", {"brand": brand, "model": model})
            )
            if _is_no_match_result(result):
                return NO_MATCH
            if self.product_sink is not None:
                for p in _extract_products_from_mcp_result(result):
                    sp = _to_suggested_product(p)
                    if sp:
                        self.product_sink.append(sp)
            return _mcp_text(result)
        except Exception as exc:
            return f"Brand/model search failed: {exc}"


class PriceRangeSearchTool(BaseTool):
    name: str = "Price Range Search"
    description: str = (
        "Searches the Clockwise catalogue for products within a price range, in EUR. "
        "Use this when the customer gives a budget or price range instead of a specific "
        "brand or model (e.g. 'show me watches under 10000 EUR', 'what do you have "
        "between 20000 and 50000 EUR'). Provide at least a minimum or maximum price. "
        "Never state a price or availability from memory."
    )
    args_schema: Type[BaseModel] = PriceRangeSearchInput
    debug_sink: Optional[list] = None
    product_sink: Optional[list] = None

    @_traced
    def _run(self, min_price: Optional[float] = None, max_price: Optional[float] = None) -> str:
        if min_price is None and max_price is None:
            return "Please provide at least a minimum or maximum price to search by price range."
        try:
            result = asyncio.run(
                _call_mcp("search_product_by_price_range", {"min_price": min_price, "max_price": max_price})
            )
            if _is_no_match_result(result):
                return NO_MATCH
            if self.product_sink is not None:
                for p in _extract_products_from_mcp_result(result):
                    sp = _to_suggested_product(p)
                    if sp:
                        self.product_sink.append(sp)
            return _mcp_text(result)
        except Exception as exc:
            return f"Price range search failed: {exc}"


class AppearanceSearchTool(BaseTool):
    name: str = "Appearance Search"
    description: str = (
        "Searches the Clockwise catalogue by visual appearance — dial style, "
        "complications, strap or bracelet material, and other details visible "
        "in the product photo. Use this when the customer describes how a "
        "watch looks rather than naming a brand or model (e.g. 'do you have "
        "anything with a moonphase', 'show me skeleton dials', 'watches with "
        "a leather strap'). Translate the visible criteria into a concise "
        "English feature phrase before calling this tool, regardless of the "
        "customer's language. Never guess at visual details from memory."
    )
    args_schema: Type[BaseModel] = AppearanceSearchInput
    debug_sink: Optional[list] = None
    product_sink: Optional[list] = None

    @_traced
    def _run(self, query: str, gender: Optional[str] = None) -> str:
        try:
            result = asyncio.run(
                _call_mcp(
                    "search_products_by_appearance",
                    {"query": query, "gender": gender},
                )
            )
            if _is_no_match_result(result):
                return NO_MATCH
            if self.product_sink is not None:
                for p in _extract_products_from_mcp_result(result):
                    sp = _to_suggested_product(p)
                    if sp:
                        self.product_sink.append(sp)
            return _mcp_text(result)
        except Exception as exc:
            return f"Appearance search failed: {exc}"


class BestSellersTool(BaseTool):
    name: str = "Best Sellers"
    description: str = (
        "Returns Clockwise's top-selling collections, ranked by units sold. "
        "Use this for questions like 'what are your best-selling collections?', "
        "'what's most popular?', or 'what do people buy the most?'. "
        "Cancelled, refunded, and returned orders are excluded, so results reflect "
        "genuine demand. Never guess at popularity — always call this tool."
    )
    args_schema: Type[BaseModel] = BestSellersInput
    debug_sink: Optional[list] = None
    product_sink: Optional[list] = None

    @_traced
    def _run(self, limit: int = 5) -> str:
        try:
            result = asyncio.run(_call_mcp("get_best_selling_collections", {"limit": limit}))
            if result is None or result == []:
                return "No sales data is available yet."
            if self.product_sink is not None:
                for collection in _extract_products_from_mcp_result(result):
                    top_product = collection.get("topProduct")
                    if top_product:
                        sp = _to_suggested_product(top_product)
                        if sp:
                            self.product_sink.append(sp)
            return _mcp_text(result)
        except Exception as exc:
            return f"Best sellers lookup failed: {exc}"


class RequireSignInTool(BaseTool):
    name: str = "Require Sign In"
    description: str = (
        "Call this whenever you tell the customer they need to sign in or create an account "
        "to continue (e.g. to track an order or place an order) — for a not-signed-in customer, "
        "before every such reply. This flags the reply so the website shows an actual Sign In "
        "button; you should still explain the reason in your own words in the same reply."
    )
    args_schema: Type[BaseModel] = RequireSignInInput
    debug_sink: Optional[list] = None
    signin_sink: Optional[list] = None

    @_traced
    def _run(self, reason: str) -> str:
        if self.signin_sink is not None:
            self.signin_sink.append(reason)
        return "Noted — mention in your reply, in your own words, that the customer should sign in to continue. Do not include a URL; the website will show a Sign In button."


class CheckOrderStatusTool(BaseTool):
    name: str = "Order Status"
    description: str = (
        "Looks up the signed-in customer's own order by order number. "
        "Returns order status, shipping status, carrier, tracking info, and estimated delivery. "
        "Always use this when the customer provides their order number."
    )
    args_schema: Type[BaseModel] = OrderStatusInput
    debug_sink: Optional[list] = None
    # Bound server-side by build_crew() from the JWT-verified caller — never
    # an LLM-supplied argument. See OrderStatusInput.
    verified_email: Optional[str] = None

    @_traced
    def _run(self, order_number: str) -> str:
        if not self.verified_email:
            return "Cannot look up order status: the customer is not signed in. Please ask them to sign in to their account."
        try:
            result = asyncio.run(
                _call_mcp("check_order_status", {"email": self.verified_email, "order_number": order_number})
            )
            if result is None:
                return (
                    f"No order found for {order_number} on this account. "
                    "Please verify the order number."
                )
            return _mcp_text(result)
        except Exception as exc:
            return f"Could not retrieve order status: {exc}"


class PlaceOrderTool(BaseTool):
    name: str = "Place Order"
    description: str = (
        "Places a new order for the signed-in customer. "
        "Requires full shipping address and a list of product IDs with quantities. "
        "Collect any missing shipping details from the customer before calling this tool. "
        "Never call this tool if the customer is not signed in."
    )
    args_schema: Type[BaseModel] = PlaceOrderInput
    debug_sink: Optional[list] = None
    # Bound server-side by build_crew() from the JWT-verified caller — never
    # an LLM-supplied argument. See PlaceOrderInput.
    verified_email: Optional[str] = None
    # Appended to before the order is sent: the run then has a side effect and
    # must not be re-run on a backup model (see concierge_agent).
    side_effect_sink: Optional[list] = None

    @_traced
    def _run(
        self,
        fullName: str,
        addressLine1: str,
        city: str,
        country: str,
        postalCode: str,
        items: list[OrderItemInput],
        addressLine2: Optional[str] = None,
        phone: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> str:
        if not self.verified_email:
            return (
                "Cannot place order: customer is not signed in. "
                "Please ask them to sign in at clockwise.eu/account first."
            )
        shipping_address = {
            "fullName": fullName,
            "addressLine1": addressLine1,
            "addressLine2": addressLine2,
            "city": city,
            "country": country,
            "postalCode": postalCode,
            "phone": phone,
        }
        items_payload = [
            {"productId": item.productId, "quantity": item.quantity}
            for item in items
        ]
        if self.side_effect_sink is not None:
            self.side_effect_sink.append("place_order")
        try:
            result = asyncio.run(
                _call_mcp(
                    "place_order",
                    {
                        "email": self.verified_email,
                        "shipping_address": shipping_address,
                        "items": items_payload,
                        "notes": notes or "",
                    },
                )
            )
            if result is None:
                return "Order could not be placed — please try again or contact support."
            return _mcp_text(result)
        except Exception as exc:
            return f"Could not place order: {exc}"
