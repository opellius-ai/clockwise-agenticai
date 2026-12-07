#!/usr/bin/env python3
"""
Product repository — read-side queries for the FastAPI layer.

All functions return plain Python dicts. Decimal / datetime values are
left as-is so the FastAPI response model handles serialisation.
"""

from __future__ import annotations

import logging
import os
import re
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from app.utils.product_images import brand_image_url

logger = logging.getLogger(__name__)

# image_url was added via migration (migrate_add_image_url.sql) and may not
# exist on older or freshly-reset databases. We check once and cache the result
# so all query functions pick the right column list without causing 500s.
_image_url_col_exists: bool | None = None

_PRODUCT_COLUMNS_BASE = """
    product_id,
    sku,
    brand,
    model,
    collection,
    case_material,
    strap_material,
    movement_type,
    case_diameter_mm,
    water_resistance_m,
    gender,
    price_eur,
    currency,
    stock_quantity,
    warranty_years,
    is_limited_edition,
    country_of_origin,
    description,
    created_at
"""


def _check_image_url_col(conn: psycopg.Connection) -> bool:
    global _image_url_col_exists
    if _image_url_col_exists is None:
        row = conn.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'clockwise' AND table_name = 'products' "
            "AND column_name = 'image_url'"
        ).fetchone()
        _image_url_col_exists = row is not None
        if not _image_url_col_exists:
            logger.warning(
                "Column clockwise.products.image_url does not exist. "
                "Run migrate_add_image_url.sql to add it. Falling back to generated placeholders."
            )
    return _image_url_col_exists


def _product_columns(conn: psycopg.Connection) -> str:
    if _check_image_url_col(conn):
        return _PRODUCT_COLUMNS_BASE + ",\n    image_url"
    return _PRODUCT_COLUMNS_BASE


# Keep the public name for backward compatibility with any direct references.
PRODUCT_COLUMNS = _PRODUCT_COLUMNS_BASE + ",\n    image_url"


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


@contextmanager
def _conn() -> Iterator[psycopg.Connection[dict[str, Any]]]:
    conn = psycopg.connect(**_conn_params())
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Mapping helpers
# ---------------------------------------------------------------------------

_CONDITIONS = ["Mint", "Excellent", "Very Good", "Excellent", "Mint", "Very Good", "Good"]


def _to_product_api(row: dict[str, Any]) -> dict[str, Any]:
    """Map a DB row to the API Product shape expected by the frontend."""
    pid = int(row["product_id"])
    stock = int(row["stock_quantity"])
    price = float(row["price_eur"]) if isinstance(row["price_eur"], Decimal) else row["price_eur"]
    diameter = float(row["case_diameter_mm"]) if isinstance(row["case_diameter_mm"], Decimal) else row["case_diameter_mm"]
    warranty = int(row["warranty_years"])
    limited = bool(row["is_limited_edition"])
    created = row["created_at"]

    year = 2019 + (pid % 7)
    condition = _CONDITIONS[pid % len(_CONDITIONS)]
    availability = "In Stock" if stock > 0 else "Reserved"
    warranty_status = f"{warranty}-year manufacturer warranty"
    is_new = pid % 10 == 0
    is_featured = limited
    is_collector = price >= 20000

    if limited:
        scarcity = f"a limited edition — only {stock} piece{'s' if stock != 1 else ''} remain"
    elif stock > 0:
        scarcity = f"currently {stock} in stock"
    else:
        scarcity = "currently out of stock, restock pending"
    agent_notes = (
        f"Part of the {row['collection']} collection, crafted in {row['country_of_origin']}. "
        f"{scarcity[0].upper()}{scarcity[1:]}. Backed by a {warranty}-year Clockwise warranty."
    )

    return {
        "id": str(pid),
        "name": row["model"],
        "brand": row["brand"],
        "model": row["model"],
        "priceEur": price,
        "caseMaterial": row["case_material"],
        "movement": row["movement_type"],
        "gender": row["gender"],
        "year": year,
        "condition": condition,
        "availability": availability,
        "description": row["description"],
        "warrantyStatus": warranty_status,
        "shippingEstimate": "6 business days",
        "imageUrl": row.get("image_url") or brand_image_url(row["brand"]),
        "isNewArrival": is_new,
        "isFeatured": is_featured,
        "isCollectorGrade": is_collector,
        "caseDiameter": f"{diameter} mm",
        "waterResistance": f"{row['water_resistance_m']} m",
        "referenceNumber": row.get("sku"),
        "agentNotes": agent_notes,
    }


# ---------------------------------------------------------------------------
# Public query functions
# ---------------------------------------------------------------------------


def list_products(
    brand: str | None = None,
    search: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    movement: str | None = None,
    case_material: str | None = None,
    gender: str | None = None,
    condition: str | None = None,
    availability: str | None = None,
    page: int = 1,
    limit: int = 24,
) -> tuple[list[dict[str, Any]], int]:
    """Return (products_page, total_count) with optional filters.

    search is a free-text match across brand, model, and description —
    distinct from brand, which is an exact-field filter used by the brand
    directory page's "view collection" links.
    """
    conditions: list[str] = []
    params: list[Any] = []

    if brand:
        conditions.append("brand ILIKE %s")
        params.append(f"%{brand}%")
    if search:
        conditions.append("(brand ILIKE %s OR model ILIKE %s OR description ILIKE %s)")
        params.extend([f"%{search}%"] * 3)
    if min_price is not None:
        conditions.append("price_eur >= %s")
        params.append(min_price)
    if max_price is not None:
        conditions.append("price_eur <= %s")
        params.append(max_price)
    if movement:
        conditions.append("movement_type ILIKE %s")
        params.append(f"%{movement}%")
    if case_material:
        conditions.append("case_material ILIKE %s")
        params.append(f"%{case_material}%")
    if gender:
        conditions.append("gender = %s")
        params.append("unisex" if gender.lower() in {"mix", "mixed", "unisex"} else gender.lower())
    if availability == "In Stock":
        conditions.append("stock_quantity > 0")
    elif availability == "Reserved":
        conditions.append("stock_quantity = 0")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * limit

    with _conn() as conn:
        cols = _product_columns(conn)
        count_row = conn.execute(
            f"SELECT COUNT(*) FROM clockwise.products {where}", params
        ).fetchone()
        total = int(count_row["count"])

        rows = conn.execute(
            f"SELECT {cols} FROM clockwise.products {where} "
            f"ORDER BY product_id LIMIT %s OFFSET %s",
            [*params, limit, offset],
        ).fetchall()

    products = [_to_product_api(r) for r in rows]
    # Post-filter condition (derived field — no DB column).
    if condition:
        products = [p for p in products if p["condition"].lower() == condition.lower()]
        total = len(products)

    return products, total


def get_product_by_id(product_id: str) -> dict[str, Any] | None:
    try:
        pid = int(product_id)
    except (ValueError, TypeError):
        return None

    with _conn() as conn:
        row = conn.execute(
            f"SELECT {_product_columns(conn)} FROM clockwise.products WHERE product_id = %s",
            (pid,),
        ).fetchone()

    return _to_product_api(row) if row else None


def list_featured_products(limit: int = 6) -> list[dict[str, Any]]:
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT {_product_columns(conn)} FROM clockwise.products "
            "WHERE is_limited_edition = TRUE ORDER BY product_id LIMIT %s",
            (limit,),
        ).fetchall()
    return [_to_product_api(r) for r in rows]


def list_new_arrivals(limit: int = 6) -> list[dict[str, Any]]:
    # "New arrivals" = product_id % 10 == 0 (deterministic subset).
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT {_product_columns(conn)} FROM clockwise.products "
            "WHERE product_id %% 10 = 0 ORDER BY product_id LIMIT %s",
            (limit,),
        ).fetchall()
    return [_to_product_api(r) for r in rows]


def list_collector_grade(limit: int = 8) -> list[dict[str, Any]]:
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT {_product_columns(conn)} FROM clockwise.products "
            "WHERE price_eur >= 20000 ORDER BY price_eur DESC LIMIT %s",
            (limit,),
        ).fetchall()
    return [_to_product_api(r) for r in rows]


_BEST_SELLER_EXCLUDED_STATUSES = ["cancelled", "refunded", "returned"]


def list_best_selling_collections(limit: int = 5) -> list[dict[str, Any]]:
    """Return the top collections by units sold (cancelled/refunded/returned
    orders excluded), for questions like "what are your best-selling
    collections?". Each collection carries its own best-selling product as
    topProduct, so the concierge has something concrete to link to rather
    than just naming the collection."""
    with _conn() as conn:
        rows = conn.execute(
            """
            WITH product_sales AS (
                SELECT
                    p.product_id, p.collection, p.brand, p.model, p.price_eur, p.image_url,
                    SUM(o.quantity) AS product_units_sold,
                    COUNT(*) AS product_order_count
                FROM clockwise.orders o
                JOIN clockwise.products p ON p.product_id = o.product_id
                WHERE NOT (o.order_status = ANY(%s))
                GROUP BY p.product_id, p.collection, p.brand, p.model, p.price_eur, p.image_url
            ),
            collection_sales AS (
                SELECT
                    collection,
                    SUM(product_units_sold) AS units_sold,
                    SUM(product_order_count) AS order_count
                FROM product_sales
                GROUP BY collection
                ORDER BY units_sold DESC
                LIMIT %s
            ),
            ranked AS (
                SELECT
                    ps.*,
                    ROW_NUMBER() OVER (
                        PARTITION BY ps.collection ORDER BY ps.product_units_sold DESC, ps.product_id
                    ) AS rn
                FROM product_sales ps
                WHERE ps.collection IN (SELECT collection FROM collection_sales)
            )
            SELECT
                cs.collection,
                cs.units_sold,
                cs.order_count,
                r.product_id AS top_product_id,
                r.brand AS top_product_brand,
                r.model AS top_product_model,
                r.price_eur AS top_product_price_eur,
                r.image_url AS top_product_image_url
            FROM collection_sales cs
            JOIN ranked r ON r.collection = cs.collection AND r.rn = 1
            ORDER BY cs.units_sold DESC
            """,
            (_BEST_SELLER_EXCLUDED_STATUSES, limit),
        ).fetchall()
    return [
        {
            "collection": r["collection"],
            "unitsSold": int(r["units_sold"]),
            "orderCount": int(r["order_count"]),
            "topProduct": {
                "id": str(r["top_product_id"]),
                "name": r["top_product_model"],
                "brand": r["top_product_brand"],
                "priceEur": float(r["top_product_price_eur"]),
                "imageUrl": r["top_product_image_url"]
                or brand_image_url(r["top_product_brand"]),
            },
        }
        for r in rows
    ]


def get_catalog_stats() -> dict[str, Any]:
    with _conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_products,
                COUNT(DISTINCT brand) AS total_brands,
                MIN(price_eur) AS min_price,
                MAX(price_eur) AS max_price,
                SUM(CASE WHEN stock_quantity > 0 THEN 1 ELSE 0 END) AS available_now
            FROM clockwise.products
            """
        ).fetchone()
    return {
        "totalProducts": int(row["total_products"]),
        "totalBrands": int(row["total_brands"]),
        "minPrice": float(row["min_price"]),
        "maxPrice": float(row["max_price"]),
        "availableNow": int(row["available_now"]),
    }


def list_brands() -> list[dict[str, Any]]:
    with _conn() as conn:
        rows = conn.execute(
            """
            SELECT
                brand,
                MIN(country_of_origin) AS country,
                COUNT(*) AS product_count
            FROM clockwise.products
            GROUP BY brand
            ORDER BY brand
            """
        ).fetchall()
    return [
        {
            "id": r["brand"].lower().replace(" ", "-"),
            "name": r["brand"],
            "country": r["country"],
            "productCount": int(r["product_count"]),
        }
        for r in rows
    ]


def search_products_by_brand_model(
    brand: str,
    model: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return products whose brand AND model both match the given terms (ILIKE)."""
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT {_product_columns(conn)} FROM clockwise.products "
            "WHERE brand ILIKE %s AND model ILIKE %s "
            "ORDER BY product_id LIMIT %s",
            (f"%{brand}%", f"%{model}%", limit),
        ).fetchall()
    return [_to_product_api(r) for r in rows]


def search_products_by_visual_description(
    query: str,
    gender: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Match products whose AI-generated image description mentions the given
    visual/appearance criteria (e.g. "moonphase", "leather strap", "skeleton
    dial"). image_description is internal-only — it is never added to
    _to_product_api()'s output — so this is the sole path that surfaces it,
    and only to the /products/search-by-appearance endpoint used by the
    concierge's Appearance Search MCP tool, never a storefront endpoint."""
    # Canonicalize common compounds before PostgreSQL stemming. The agent
    # translates other languages to English, while these aliases make natural
    # variants such as "moonphase" match descriptions that say "moon phase".
    query = re.sub(r"\bmoon[ -]?phase\b", "moon phase", query, flags=re.IGNORECASE)
    query = re.sub(r"\bsub[ -]?dials?\b", "sub dial", query, flags=re.IGNORECASE)

    filters = [
        "image_description IS NOT NULL",
        "to_tsvector('english', image_description) @@ search.terms",
    ]
    params: list[Any] = [query]
    if gender:
        filters.append("gender = %s")
        params.append(
            "unisex" if gender.lower() in {"mix", "mixed", "unisex"} else gender.lower()
        )
    params.append(limit)

    with _conn() as conn:
        rows = conn.execute(
            "WITH search AS (SELECT websearch_to_tsquery('english', %s) AS terms) "
            "SELECT product_id, brand, model, price_eur, image_url, image_description, "
            "ts_rank_cd(to_tsvector('english', image_description), search.terms) AS relevance "
            "FROM clockwise.products CROSS JOIN search "
            f"WHERE {' AND '.join(filters)} "
            "ORDER BY relevance DESC, product_id LIMIT %s",
            params,
        ).fetchall()
    return [
        {
            "id": str(r["product_id"]),
            "name": r["model"],
            "brand": r["brand"],
            "priceEur": float(r["price_eur"]),
            "imageUrl": r["image_url"] or brand_image_url(r["brand"]),
            "imageDescription": r["image_description"],
        }
        for r in rows
    ]


def get_product_for_order(product_id: int) -> dict[str, Any] | None:
    """Lightweight fetch for order confirmation — returns None if not found."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT product_id, brand, model, price_eur, stock_quantity "
            "FROM clockwise.products WHERE product_id = %s",
            (product_id,),
        ).fetchone()
    return dict(row) if row else None
