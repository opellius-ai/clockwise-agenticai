from __future__ import annotations

from typing import Optional

from app.models.base import PayloadModel


class ShippingAddress(PayloadModel):
    fullName: str
    addressLine1: str
    addressLine2: Optional[str] = None
    city: str
    country: str
    postalCode: str
    phone: Optional[str] = None
