from __future__ import annotations

from fastapi import APIRouter

from app.db.postgres.repositories.products import list_brands
from app.models.brand import Brand

router = APIRouter(prefix="/brands", tags=["brands"])


@router.get("", response_model=list[Brand])
async def get_brands() -> list[Brand]:
    return [Brand(**b) for b in list_brands()]
