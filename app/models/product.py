from __future__ import annotations

from typing import Literal, Optional

from app.models.base import PayloadModel


class Product(PayloadModel):
    id: str
    name: str
    brand: str
    model: str
    priceEur: float
    caseMaterial: str
    movement: str
    gender: Literal["men", "women", "unisex"]
    year: int
    condition: str
    availability: str
    description: str
    warrantyStatus: str
    shippingEstimate: str
    imageUrl: str
    isNewArrival: bool
    isFeatured: bool
    isCollectorGrade: bool
    caseDiameter: Optional[str] = None
    waterResistance: Optional[str] = None
    powerReserve: Optional[str] = None
    referenceNumber: Optional[str] = None
    serialNumber: Optional[str] = None
    includesBox: Optional[bool] = None
    includesPapers: Optional[bool] = None
    # Narrative detail beyond the storefront description (collection,
    # provenance, limited-edition status, stock, warranty length) — not
    # rendered on the product page, exists for the concierge to draw on.
    agentNotes: Optional[str] = None


class SuggestedProduct(PayloadModel):
    """Lightweight product summary for the concierge's suggested-product
    cards (image, name, price, link) — a narrowed view of Product, not a
    replacement for it."""
    id: str
    name: str
    brand: str
    priceEur: float
    imageUrl: str


class ProductVisualMatch(SuggestedProduct):
    """SuggestedProduct plus the AI-generated image description. Internal
    only — returned solely by the /products/search-by-appearance endpoint for
    the concierge's Appearance Search MCP tool, never by any Product-based
    storefront endpoint, so imageDescription never reaches the frontend."""
    imageDescription: str


class ProductList(PayloadModel):
    products: list[Product]
    total: int
    page: int
    limit: int


class CatalogStats(PayloadModel):
    totalProducts: int
    totalBrands: int
    minPrice: float
    maxPrice: float
    availableNow: int


class BestSellingCollection(PayloadModel):
    collection: str
    unitsSold: int
    orderCount: int
    # The collection's own best-selling product — gives the concierge a
    # concrete, linkable item rather than just a collection name.
    topProduct: SuggestedProduct
