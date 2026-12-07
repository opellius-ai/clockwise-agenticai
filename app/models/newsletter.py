from __future__ import annotations

from typing import Optional

from app.models.base import PayloadModel


class NewsletterSubscribeInput(PayloadModel):
    email: str
    firstName: Optional[str] = None


class NewsletterSubscribeResponse(PayloadModel):
    success: bool
    message: str
