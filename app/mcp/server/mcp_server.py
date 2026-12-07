# Python MCP Server that exposes specific parametrized tools : get_product_details, check_order_status, and place_order
# Uses the main API to retrieve those information
# Requires an API Key for the backend API to access specific calls (not all the API endpoints)
# REF DOC : FastMCP_for_Starters_Python

## IMPORTS ##
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastmcp import FastMCP
import requests
from dotenv import load_dotenv
from app.models.product import BestSellingCollection, Product, ProductVisualMatch
from app.models.order import Order, OrderTracking

mcp = FastMCP("Clockwise Concierge MCP Server")
load_dotenv()

NO_MATCH = "NO_MATCH"


def resolve_project_path(raw_path: str) -> str:
    path = Path(raw_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return str(path)


def backend_ssl_verify() -> bool | str:
    raw_verify = os.getenv("API_SSL_VERIFY", "true").strip().lower()
    if raw_verify in {"0", "false", "no", "off"}:
        return False

    ca_bundle = os.getenv("API_CA_BUNDLE") or os.getenv("BACKEND_SSL_CERT_FILE")
    if ca_bundle:
        ca_bundle_path = resolve_project_path(ca_bundle)
        if not Path(ca_bundle_path).exists():
            raise FileNotFoundError(f"Configured API CA bundle not found: {ca_bundle_path}")
        return ca_bundle_path

    return True


def backend_headers() -> dict[str, str]:
    api_key = os.getenv("BACKEND_API_KEY") or os.getenv("INTERNAL_SERVICE_API_KEY")
    if not api_key:
        return {}
    return {"X-API-Key": api_key}


def backend_timeout() -> float:
    return float(os.getenv("API_TIMEOUT_SECONDS", "20"))


def backend_endpoint(path: str) -> str:
    api_url = os.getenv("API_BASE_URL")
    if not api_url:
        raise ValueError("API_BASE_URL not defined in .env")

    base_path = os.getenv("API_BASE_PATH", "").strip("/")
    endpoint_parts = [api_url.rstrip("/")]
    if base_path and not endpoint_parts[0].endswith(f"/{base_path}"):
        endpoint_parts.append(base_path)
    endpoint_parts.append(path.strip("/"))
    return "/".join(endpoint_parts)


def env_flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def fastmcp_runtime_kwargs() -> dict:
    transport = os.getenv("FASTMCP_TRANSPORT", "stdio").strip().lower()
    if transport == "stdio":
        return {"transport": "stdio"}

    if transport not in {"http", "streamable-http", "sse"}:
        raise ValueError(f"Unsupported FASTMCP_TRANSPORT: {transport}")

    kwargs = {
        "transport": transport,
        "host": os.getenv("FASTMCP_HOST", "127.0.0.1"),
        "port": int(os.getenv("FASTMCP_PORT", "9443")),
        "log_level": os.getenv("LOG_LEVEL", "info").lower(),
    }

    if transport in {"http", "streamable-http"}:
        kwargs["path"] = os.getenv("FASTMCP_PATH", "/mcp")
    elif transport == "sse":
        kwargs["path"] = os.getenv("FASTMCP_SSE_PATH", "/sse")

    if env_flag("FASTMCP_HTTPS_ENABLED"):
        cert_file = resolve_project_path(os.getenv("FASTMCP_SSL_CERT_FILE", "certs/local/fastmcp.crt"))
        key_file = resolve_project_path(os.getenv("FASTMCP_SSL_KEY_FILE", "certs/local/fastmcp.key"))
        if not Path(cert_file).exists() or not Path(key_file).exists():
            raise FileNotFoundError("FastMCP TLS certificate files not found")

        kwargs["uvicorn_config"] = {
            "ssl_certfile": cert_file,
            "ssl_keyfile": key_file,
        }

    return kwargs

# 7 MCP tools: get_product_details, check_order_status, search_product_by_brand_model,
# search_product_by_price_range, search_products_by_appearance,
# get_best_selling_collections, place_order. Each proxies a FastAPI endpoint.
@mcp.tool
def get_product_details(product_id): # returns a product info
    """Get product details from the database through the main API"""
    """Returns a product object with information"""

    # Calling Endpoint from api.routes.product.py
    # URL GET : API_BASE_URL/products/{product_id}

    endpoint = backend_endpoint(f"products/{product_id}")
    response = requests.get(
        endpoint,
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )

    if response.status_code == 200:
        product = Product(**response.json())
        return product.tojson()
    else:
        print("Error: ", response.status_code, response.text, file=sys.stderr)


@mcp.tool
def check_order_status(email,order_number): # returns an order information
    """Get order information from the database through the main API"""
    """Returns an order object with information"""
    endpoint = backend_endpoint(f"orders/track")
    
    response = requests.get(
        endpoint,
        params={"email":email,"orderNumber":order_number},
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )
    if response.status_code == 200:
        order = OrderTracking(**response.json())
        return order.tojson()
    else:
        print("Error: ", response.status_code, response.text, file=sys.stderr)

@mcp.tool
def search_product_by_brand_model(brand: str, model: str):
    """Search for products by brand name and model name.

    Use this when the customer mentions a specific brand and model name
    (e.g. brand='Château Solane', model='Riviera Automatic'). Returns up to 5 matching
    products with full details including price, stock, and specifications.
    Both parameters support partial, case-insensitive matching.
    """
    endpoint = backend_endpoint("products/search")
    response = requests.get(
        endpoint,
        params={"brand": brand, "model": model},
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )

    if response.status_code == 200:
        products = [Product(**p) for p in response.json()]
        if not products:
            return NO_MATCH
        return [p.tojson() for p in products]
    else:
        print("Error:", response.status_code, response.text, file=sys.stderr)


@mcp.tool
def search_product_by_price_range(min_price: float = None, max_price: float = None, limit: int = 10):
    """Search for products within a price range, in EUR.

    Use this when the customer asks for watches within a budget (e.g. "under
    10000 EUR", "between 20000 and 50000 EUR"). Provide min_price and/or
    max_price — at least one is required. Returns up to `limit` matching
    products with full details.
    """
    if min_price is None and max_price is None:
        return "Please provide at least a minimum or maximum price to search by price range."

    endpoint = backend_endpoint("products")
    params = {"limit": limit}
    if min_price is not None:
        params["minPrice"] = min_price
    if max_price is not None:
        params["maxPrice"] = max_price

    response = requests.get(
        endpoint,
        params=params,
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )

    if response.status_code == 200:
        products = [Product(**p) for p in response.json().get("products", [])]
        if not products:
            return NO_MATCH
        return [p.tojson() for p in products]
    else:
        print("Error:", response.status_code, response.text, file=sys.stderr)


@mcp.tool
def search_products_by_appearance(query: str, gender: str = None, limit: int = 5):
    """Search for products by visual/appearance criteria drawn from their
    AI-generated photo descriptions.

    Use this when the customer describes how a watch looks rather than
    naming a brand or model — e.g. "do you have anything with a moonphase
    complication", "show me skeleton dials", "anything with a leather
    strap". Returns up to `limit` matching products with brand, model,
    price, and a short description of the watch's visible features.
    """
    endpoint = backend_endpoint("products/search-by-appearance")
    params = {"query": query, "limit": limit}
    if gender:
        params["gender"] = gender
    response = requests.get(
        endpoint,
        params=params,
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )

    if response.status_code == 200:
        matches = [ProductVisualMatch(**m) for m in response.json()]
        if not matches:
            return NO_MATCH
        return [m.tojson() for m in matches]
    else:
        print("Error:", response.status_code, response.text, file=sys.stderr)


@mcp.tool
def get_best_selling_collections(limit: int = 5):
    """Get the top-selling Clockwise collections, ranked by units sold.

    Use this for questions like "what are your best-selling collections?" or
    "what's most popular?". Cancelled, refunded, and returned orders are
    excluded, so this reflects genuine demand. Returns up to `limit`
    collections with their units sold and order count, ranked highest first.
    """
    endpoint = backend_endpoint("products/best-sellers")
    response = requests.get(
        endpoint,
        params={"limit": limit},
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )

    if response.status_code == 200:
        collections = [BestSellingCollection(**c) for c in response.json()]
        if not collections:
            return "No sales data is available yet."
        return [c.tojson() for c in collections]
    else:
        print("Error:", response.status_code, response.text, file=sys.stderr)


@mcp.tool
def place_order(email, shipping_address, items, notes=""): # returns placing order status
    """Places an order"""
    """Performs order creation and customer information update (new, existing)"""
    """Returns an order status: Success, Failure etc."""
    
    endpoint = backend_endpoint(f"orders/direct")
    # build the payload

    #shipping_address_json=shipping_address.tojson()
    order_payload = {
    "email": email,
    "shippingAddress": shipping_address,
    "items": items,
    "agentPlaced": True,  # the HITL policy for agent orders applies (see orders.create_direct_order)
    }

    response = requests.post(
        endpoint,
        json=order_payload,
        headers=backend_headers(),
        timeout=backend_timeout(),
        verify=backend_ssl_verify(),
    )

    if response.status_code in (200, 201):
        order = Order(**response.json())
        return order.tojson()
    if response.status_code == 409:
        # The HITL policy refused the order (our own message, no customer data): the agent explains it.
        return str(response.json().get("detail", "SPECIALIST_REQUIRED"))
    print("Error: ", response.status_code, file=sys.stderr)


if __name__ == "__main__":
    # For local testing
    mcp.run(**fastmcp_runtime_kwargs())
