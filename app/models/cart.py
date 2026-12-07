from __future__ import annotations

from app.models.base import PayloadModel
from app.models.product import Product


class CartItem(PayloadModel):
    id: str
    productId: str
    product: Product
    quantity: int
    unitPriceEur: float


class Cart(PayloadModel):
    sessionId: str
    items: list[CartItem]
    subtotalEur: float
    shippingEur: float
    totalEur: float


class CartItemInput(PayloadModel):
    sessionId: str
    productId: str
    quantity: int
