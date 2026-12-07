from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query

from app.db.postgres.repositories.products import (
    get_catalog_stats,
    get_product_by_id,
    list_best_selling_collections,
    list_collector_grade,
    list_featured_products,
    list_new_arrivals,
    list_products,
    search_products_by_brand_model,
    search_products_by_visual_description,
)
from app.models.product import (
    BestSellingCollection,
    CatalogStats,
    Product,
    ProductList,
    ProductVisualMatch,
)

router = APIRouter(prefix="/products", tags=["products"])


# ---------------------------------------------------------------------------
# Endpoints — specific paths before /{id}
# ---------------------------------------------------------------------------


@router.get("/featured", response_model=list[Product])
async def list_featured() -> list[Product]:
    return [Product(**p) for p in list_featured_products()]


@router.get("/new-arrivals", response_model=list[Product])
async def list_new() -> list[Product]:
    return [Product(**p) for p in list_new_arrivals()]


@router.get("/collector-grade", response_model=list[Product])
async def list_collector() -> list[Product]:
    return [Product(**p) for p in list_collector_grade()]


@router.get("/catalog-stats", response_model=CatalogStats)
async def catalog_stats() -> CatalogStats:
    return CatalogStats(**get_catalog_stats())


@router.get("/best-sellers", response_model=list[BestSellingCollection])
async def best_sellers(limit: int = Query(5, ge=1, le=20)) -> list[BestSellingCollection]:
    return [BestSellingCollection(**c) for c in list_best_selling_collections(limit=limit)]


@router.get("", response_model=ProductList)
async def list_all(
    brand: Optional[str] = Query(None),
    search: Optional[str] = Query(None, description="Free-text match across brand, model, and description"),
    minPrice: Optional[float] = Query(None),
    maxPrice: Optional[float] = Query(None),
    movement: Optional[str] = Query(None),
    caseMaterial: Optional[str] = Query(None),
    gender: Optional[Literal["men", "women", "unisex"]] = Query(None),
    condition: Optional[str] = Query(None),
    availability: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=100),
) -> ProductList:
    products, total = list_products(
        brand=brand,
        search=search,
        min_price=minPrice,
        max_price=maxPrice,
        movement=movement,
        case_material=caseMaterial,
        gender=gender,
        condition=condition,
        availability=availability,
        page=page,
        limit=limit,
    )
    return ProductList(
        products=[Product(**p) for p in products],
        total=total,
        page=page,
        limit=limit,
    )


@router.get("/search", response_model=list[Product])
async def search_by_brand_model(
    brand: str = Query(..., description="Brand name (partial match)"),
    model: str = Query(..., description="Model name (partial match)"),
    limit: int = Query(5, ge=1, le=20),
) -> list[Product]:
    """Find products by brand and model name using case-insensitive partial matching."""
    results = search_products_by_brand_model(brand=brand, model=model, limit=limit)
    return [Product(**p) for p in results]


@router.get("/search-by-appearance", response_model=list[ProductVisualMatch])
async def search_by_appearance(
    query: str = Query(..., description="Visual/appearance criteria, e.g. 'moonphase', 'skeleton dial', 'leather strap'"),
    gender: Optional[Literal["men", "women", "unisex"]] = Query(None),
    limit: int = Query(5, ge=1, le=20),
) -> list[ProductVisualMatch]:
    """Matches products by their AI-generated image description. Not linked
    from the storefront frontend — used by the concierge's Appearance Search
    MCP tool (see mcp_server.py)."""
    results = search_products_by_visual_description(
        query=query,
        gender=gender,
        limit=limit,
    )
    return [ProductVisualMatch(**r) for r in results]


@router.get("/{product_id}", response_model=Product)
async def get_product(product_id: str) -> Product:
    product = get_product_by_id(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return Product(**product)
