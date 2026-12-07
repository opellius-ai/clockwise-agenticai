"""
In-memory cart — keyed by session ID.

Each cart item holds a copy of the Product dict so the frontend receives
fully hydrated CartItem objects. Cart state does not persist between
server restarts; this is appropriate for a demo.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.db.postgres.repositories.products import get_product_by_id
from app.models.cart import Cart, CartItem, CartItemInput

router = APIRouter(prefix="/cart", tags=["cart"])

# session_id → list of {id, productId, product, quantity, unitPriceEur}
_carts: dict[str, list[dict[str, Any]]] = {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SHIPPING_EUR = 0.0  # Free shipping for luxury items


def _build_cart(session_id: str) -> Cart:
    items = _carts.get(session_id, [])
    subtotal = sum(i["unitPriceEur"] * i["quantity"] for i in items)
    return Cart(
        sessionId=session_id,
        items=[CartItem(**i) for i in items],
        subtotalEur=subtotal,
        shippingEur=SHIPPING_EUR,
        totalEur=subtotal + SHIPPING_EUR,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("", response_model=Cart)
async def get_cart(sessionId: str) -> Cart:
    return _build_cart(sessionId)


@router.post("/items", response_model=Cart)
async def add_cart_item(body: CartItemInput) -> Cart:
    product_data = get_product_by_id(body.productId)
    if product_data is None:
        raise HTTPException(status_code=404, detail="Product not found")

    session_items = _carts.setdefault(body.sessionId, [])

    existing = next((i for i in session_items if i["productId"] == body.productId), None)
    if existing:
        existing["quantity"] += body.quantity
    else:
        session_items.append(
            {
                "id": str(uuid.uuid4()),
                "productId": body.productId,
                "product": product_data,
                "quantity": body.quantity,
                "unitPriceEur": product_data["priceEur"],
            }
        )

    return _build_cart(body.sessionId)


@router.delete("/items/{item_id}", response_model=Cart)
async def remove_cart_item(item_id: str, sessionId: str) -> Cart:
    session_items = _carts.get(sessionId, [])
    _carts[sessionId] = [i for i in session_items if i["id"] != item_id]
    return _build_cart(sessionId)
