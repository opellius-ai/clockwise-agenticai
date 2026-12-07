from __future__ import annotations

from typing import Optional

from app.models.address import ShippingAddress
from app.models.base import PayloadModel


class OrderItem(PayloadModel):
    productId: str
    productName: str
    brand: str
    model: str
    quantity: int
    unitPriceEur: float


class Order(PayloadModel):
    id: str
    orderNumber: str
    email: str
    items: list[OrderItem]
    shippingAddress: ShippingAddress
    subtotalEur: float
    shippingEur: float
    totalEur: float
    status: str
    createdAt: str


class OrderInput(PayloadModel):
    sessionId: str
    email: str
    shippingAddress: ShippingAddress
    notes: Optional[str] = None


class DirectOrderItemInput(PayloadModel):
    productId: str
    quantity: int


class DirectOrderInput(PayloadModel):
    email: str
    shippingAddress: ShippingAddress
    items: list[DirectOrderItemInput]
    notes: Optional[str] = None
    # Set by the agent's MCP server: the HITL policy for orders the agent places applies
    # (approval from one amount, a specialist from a higher one). It only ever restricts.
    agentPlaced: bool = False


class TrackingEvent(PayloadModel):
    date: str
    status: str
    location: str


class OrderTracking(PayloadModel):
    orderNumber: str
    status: str
    watchName: str
    estimatedDelivery: str
    carrier: str
    deliveryCountry: str
    trackingNumber: Optional[str] = None
    trackingUrl: Optional[str] = None
    events: Optional[list[TrackingEvent]] = None
