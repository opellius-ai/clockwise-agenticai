from __future__ import annotations

from typing import Optional

from app.models.base import PayloadModel


class Brand(PayloadModel):
    id: str
    name: str
    country: str
    description: Optional[str] = None
    productCount: int
