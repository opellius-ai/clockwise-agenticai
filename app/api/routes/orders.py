"""
Order routes — place orders (via clockwise.orders) and track them.
"""

from __future__ import annotations

import logging
import os
from decimal import Decimal
from typing import Annotated, Any, Optional

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from psycopg.rows import dict_row
from pydantic import BaseModel

from app.api.internal_access import verify_internal_service_key
from app.api.security import get_current_user, get_optional_user
from app.db.postgres.repositories import support_queries as sq
from app.escalation import check as escalation
from app.models.order import (
    DirectOrderInput,
    Order,
    OrderInput,
    OrderItem,
    OrderTracking,
    ShippingAddress,
    TrackingEvent,
)


class OrderSummary(BaseModel):
    order_number: str
    order_date: str
    order_status: str
    shipping_status: str
    product_id: str
    product_name: str
    brand: str
    model: str
    quantity: int
    total_amount_eur: float
    shipping_city: str
    shipping_country: str
    shipping_postal_code: str
    estimated_delivery_date: Optional[str] = None
    tracking_number: Optional[str] = None
    shipping_carrier: Optional[str] = None

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orders", tags=["orders"])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

# Import cart state to read items at checkout.
from app.api.routes.cart import _carts  # noqa: E402


def _conn_params() -> dict[str, Any]:
    params: dict[str, Any] = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
        "row_factory": dict_row,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def _get_customer_id_for_email(email: str) -> int | None:
    with psycopg.connect(**_conn_params()) as conn:
        row = conn.execute(
            "SELECT customer_id FROM clockwise.customers WHERE lower(email) = lower(%s) LIMIT 1",
            (email,),
        ).fetchone()
    return int(row["customer_id"]) if row else None


def _to_float(v: Any) -> float:
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


def _line_value(line: Any, key: str) -> Any:
    if isinstance(line, dict):
        return line[key]
    return getattr(line, key)


def _line_value_or_none(line: Any, key: str) -> Any:
    if isinstance(line, dict):
        return line.get(key)
    return getattr(line, key, None)


def _build_shipping_dict(addr: ShippingAddress) -> dict[str, str]:
    return {
        "country": addr.country,
        "city": addr.city,
        "postal_code": addr.postalCode,
    }


def _resolve_order_email(
    current_user: Optional[dict],
    x_api_key: Optional[str],
    body_email: str,
) -> str:
    """Authoritative email for a new order — never the raw request body on
    its own. A signed-in customer's own JWT always wins; a client-supplied
    email is only trusted when the caller is our own MCP server (internal
    service key), which only ever forwards a JWT-verified email in the first
    place (see PlaceOrderTool.verified_email in crewai_agent_tools.py)."""
    if current_user:
        return current_user["email"]
    if verify_internal_service_key(x_api_key):
        return body_email
    raise HTTPException(status_code=401, detail="Sign in required to place an order.")


def _create_order_from_lines(
    email: str,
    shipping_address: ShippingAddress,
    order_lines: list[Any],
    pending_approval: bool = False,
) -> Order:
    if not order_lines:
        raise HTTPException(status_code=400, detail="Order items are required")

    customer_id = _get_customer_id_for_email(email)
    if customer_id is None:
        raise HTTPException(
            status_code=400,
            detail="No account found for this email. Please register first.",
        )

    shipping_dict = _build_shipping_dict(shipping_address)
    order_items: list[OrderItem] = []
    last_result: dict[str, Any] = {}

    for line in order_lines:
        product_id = int(_line_value(line, "productId"))
        quantity = int(_line_value(line, "quantity"))
        result = sq.place_order(
            customer_id=customer_id,
            product_id=product_id,
            quantity=quantity,
            shipping_address=shipping_dict,
            pending_approval=pending_approval,
        )
        if not result.get("success"):
            error = result.get("error", {})
            raise HTTPException(status_code=400, detail=error.get("message", "Order failed"))

        last_result = result
        product = result["product"]
        order = result["order"]
        fallback_unit_price = _line_value_or_none(line, "unitPriceEur")
        order_items.append(OrderItem(
            productId=str(product_id),
            productName=f"{product['brand']} {product['model']}",
            brand=product["brand"],
            model=product["model"],
            quantity=quantity,
            unitPriceEur=_to_float(order.get("unit_price_eur", fallback_unit_price)),
        ))

    subtotal = sum(item.unitPriceEur * item.quantity for item in order_items)
    order_data = last_result["order"]

    return Order(
        id=str(order_data.get("order_id", "")),
        orderNumber=str(order_data["order_number"]),
        email=email,
        items=order_items,
        shippingAddress=shipping_address,
        subtotalEur=subtotal,
        shippingEur=0.0,
        totalEur=subtotal,
        status=str(order_data.get("order_status", "confirmed")),
        createdAt=str(order_data.get("order_date", "")),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/my", response_model=list[OrderSummary])
async def get_my_orders(
    current_user: Annotated[dict, Depends(get_current_user)],
) -> list[OrderSummary]:
    """Return all orders for the authenticated customer, newest first."""
    email = current_user["email"]
    with psycopg.connect(**_conn_params()) as conn:
        rows = conn.execute(
            """
            SELECT o.order_number, o.order_date, o.order_status, o.shipping_status,
                   o.quantity, o.total_amount_eur,
                   o.shipping_city, o.shipping_country, o.shipping_postal_code,
                   o.estimated_delivery_date, o.tracking_number, o.shipping_carrier,
                   p.product_id, p.brand, p.model
            FROM clockwise.orders o
            JOIN clockwise.customers c ON c.customer_id = o.customer_id
            JOIN clockwise.products  p ON p.product_id  = o.product_id
            WHERE lower(c.email) = lower(%s)
            ORDER BY o.order_date DESC
            """,
            (email,),
        ).fetchall()

    return [
        OrderSummary(
            order_number=r["order_number"],
            order_date=str(r["order_date"]),
            order_status=r["order_status"],
            shipping_status=r["shipping_status"],
            product_id=str(r["product_id"]),
            product_name=f"{r['brand']} {r['model']}",
            brand=r["brand"],
            model=r["model"],
            quantity=int(r["quantity"]),
            total_amount_eur=float(r["total_amount_eur"]),
            shipping_city=r["shipping_city"],
            shipping_country=r["shipping_country"],
            shipping_postal_code=r["shipping_postal_code"],
            estimated_delivery_date=str(r["estimated_delivery_date"]) if r["estimated_delivery_date"] else None,
            tracking_number=r["tracking_number"],
            shipping_carrier=r["shipping_carrier"],
        )
        for r in rows
    ]


@router.get("/track", response_model=OrderTracking)
async def track_order(
    email: str = Query(...),
    orderNumber: str = Query(...),
) -> OrderTracking:
    result = sq.check_order_status(order_number=orderNumber, customer_email=email)

    if not result.get("success"):
        raise HTTPException(status_code=404, detail="Order not found")

    order = result["order"]
    product = result["product"]
    customer = result.get("customer_summary", {})

    delivery_dest = customer.get("delivery_destination", {})
    delivery_country = delivery_dest.get("country", "") if isinstance(delivery_dest, dict) else ""

    est_delivery = order.get("estimated_delivery_date") or "To be confirmed"
    carrier = order.get("shipping_carrier") or "Pending assignment"
    tracking_num = order.get("tracking_number")

    watch_name = f"{product['brand']} {product['model']}"

    shipping_status = order.get("shipping_status", "not_shipped")
    status_label_map = {
        "not_shipped": "Preparing",
        "label_created": "Label Created",
        "in_transit": "In Transit",
        "out_for_delivery": "Out for Delivery",
        "delivered": "Delivered",
        "delayed": "Delayed",
        "returned_to_sender": "Returned",
    }
    display_status = status_label_map.get(shipping_status, shipping_status.replace("_", " ").title())

    events: list[TrackingEvent] = []
    if order.get("order_date"):
        events.append(TrackingEvent(
            date=str(order["order_date"]),
            status="Order Confirmed",
            location="Clockwise Warehouse",
        ))
    if shipping_status not in ("not_shipped",):
        events.insert(0, TrackingEvent(
            date=str(order.get("updated_at", order["order_date"])),
            status=display_status,
            location=delivery_country or "En Route",
        ))

    return OrderTracking(
        orderNumber=order["order_number"],
        status=display_status,
        watchName=watch_name,
        estimatedDelivery=str(est_delivery),
        carrier=str(carrier),
        deliveryCountry=str(delivery_country),
        trackingNumber=tracking_num,
        events=events,
    )


@router.post("", response_model=Order, status_code=201)
async def create_order(
    body: OrderInput,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
    x_api_key: Annotated[Optional[str], Header()] = None,
) -> Order:
    cart_items = _carts.get(body.sessionId, [])
    if not cart_items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    email = _resolve_order_email(current_user, x_api_key, body.email)
    order = _create_order_from_lines(email, body.shippingAddress, cart_items)
    _carts.pop(body.sessionId, None)
    return order


@router.post("/direct", response_model=Order, status_code=201)
async def create_direct_order(
    body: DirectOrderInput,
    current_user: Annotated[Optional[dict], Depends(get_optional_user)],
    x_api_key: Annotated[Optional[str], Header()] = None,
) -> Order:
    email = _resolve_order_email(current_user, x_api_key, body.email)
    pending = False
    if body.agentPlaced:
        # HITL policy for orders the agent places (app/escalation/hitl_policy.json, "place_order").
        lines = [(int(_line_value(i, "productId")), int(_line_value(i, "quantity"))) for i in body.items]
        total = sq.order_total_eur(lines) if lines else None
        gate = escalation.place_order_gate(total) if total is not None else "place"
        logger.info("place_order gate=%s band=%s", gate, escalation.band(total))
        if gate == "specialist":
            raise HTTPException(status_code=409, detail=(
                "SPECIALIST_REQUIRED: orders of this value are handled by a Clockwise specialist. "
                "The order was not placed."))
        pending = gate == "approval"
    return _create_order_from_lines(email, body.shippingAddress, body.items, pending_approval=pending)


@router.get("/{order_id}", response_model=Order)
async def get_order(
    order_id: str,
    current_user: Annotated[dict, Depends(get_current_user)],
) -> Order:
    with psycopg.connect(**_conn_params()) as conn:
        row = conn.execute(
            """
            SELECT o.order_id, o.order_number, o.order_status, o.total_amount_eur,
                   o.unit_price_eur, o.quantity, o.order_date,
                   o.shipping_country, o.shipping_city, o.shipping_postal_code,
                   c.email, c.first_name, c.last_name,
                   c.address_line_1, c.address_line_2,
                   p.product_id, p.brand, p.model
            FROM clockwise.orders o
            JOIN clockwise.customers c ON c.customer_id = o.customer_id
            JOIN clockwise.products p ON p.product_id = o.product_id
            WHERE (o.order_number = %s OR o.order_id::text = %s)
              AND lower(c.email) = lower(%s)
            LIMIT 1
            """,
            (order_id, order_id, current_user["email"]),
        ).fetchone()

    # Same 404 whether the order doesn't exist or belongs to someone else —
    # distinguishing the two would let a caller probe for valid order ids.
    if row is None:
        raise HTTPException(status_code=404, detail="Order not found")

    total = _to_float(row["total_amount_eur"])
    unit = _to_float(row["unit_price_eur"])

    return Order(
        id=str(row["order_id"]),
        orderNumber=row["order_number"],
        email=row["email"],
        items=[
            OrderItem(
                productId=str(row["product_id"]),
                productName=f"{row['brand']} {row['model']}",
                brand=row["brand"],
                model=row["model"],
                quantity=int(row["quantity"]),
                unitPriceEur=unit,
            )
        ],
        shippingAddress=ShippingAddress(
            fullName=f"{row['first_name']} {row['last_name']}",
            addressLine1=row["address_line_1"] or "",
            addressLine2=row.get("address_line_2"),
            city=row["shipping_city"],
            country=row["shipping_country"],
            postalCode=row["shipping_postal_code"],
        ),
        subtotalEur=total,
        shippingEur=0.0,
        totalEur=total,
        status=row["order_status"],
        createdAt=str(row["order_date"]),
    )
