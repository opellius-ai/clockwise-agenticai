#!/usr/bin/env python3
"""Assign an exclusive complete-watch photograph to each Clockwise brand.

Requires data/input/migrate_add_image_url.sql to have been run first.
Every product from a brand receives that brand's image, and no image is shared
across brands. The canonical mapping lives in app.utils.product_images.

Re-running is safe and idempotent. When a product's image changes, its
image_description (used only by the concierge's appearance search) is cleared
so scripts/describe_product_images.py regenerates it.

Usage:
    python scripts/assign_product_images.py

Environment variables (read from .env or the shell):
    POSTGRES_HOST       default: localhost
    POSTGRES_PORT       default: 5432
    POSTGRES_DB         default: clockwise
    POSTGRES_USER       default: clockwise_app
    POSTGRES_PASSWORD
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.utils.product_images import BRAND_IMAGE_URLS, brand_image_url

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

PUBLIC_DIR = (
    REPO_ROOT / "apps" / "frontend-replit" / "artifacts" / "clockwise" / "public"
)


def _conn_params() -> dict[str, Any]:
    params: dict[str, Any] = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "clockwise_app"),
        "row_factory": dict_row,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def validate_catalog_assets(brands: set[str]) -> None:
    unknown_brands = brands - BRAND_IMAGE_URLS.keys()
    if unknown_brands:
        raise RuntimeError(
            "Brands without an exclusive image: " + ", ".join(sorted(unknown_brands))
        )

    missing = [
        url
        for brand, url in BRAND_IMAGE_URLS.items()
        if brand in brands and not (PUBLIC_DIR / url.removeprefix("/")).is_file()
    ]
    if missing:
        raise RuntimeError(
            "Configured product images do not exist: " + ", ".join(sorted(missing))
        )


def main() -> None:
    with psycopg.connect(**_conn_params()) as conn:
        has_image_description = conn.execute(
            "SELECT EXISTS ("
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'clockwise' "
            "AND table_name = 'products' "
            "AND column_name = 'image_description'"
            ") AS exists"
        ).fetchone()["exists"]

        descriptions_by_url: dict[str, str] = {}
        if has_image_description:
            description_rows = conn.execute(
                "SELECT image_url, MAX(image_description) AS image_description "
                "FROM clockwise.products "
                "WHERE image_url IS NOT NULL AND image_description IS NOT NULL "
                "GROUP BY image_url"
            ).fetchall()
            descriptions_by_url = {
                row["image_url"]: row["image_description"]
                for row in description_rows
            }

        rows = conn.execute(
            "SELECT product_id, brand FROM clockwise.products ORDER BY product_id"
        ).fetchall()

        if not rows:
            logger.warning("No products found — nothing to do.")
            return

        validate_catalog_assets({row["brand"] for row in rows})

        counts: dict[str, int] = {}
        for row in rows:
            image_url = brand_image_url(row["brand"])
            counts[image_url] = counts.get(image_url, 0) + 1
            if has_image_description:
                conn.execute(
                    "UPDATE clockwise.products "
                    "SET image_description = CASE "
                    "WHEN image_url IS DISTINCT FROM %s THEN %s "
                    "ELSE image_description END, image_url = %s "
                    "WHERE product_id = %s",
                    (
                        image_url,
                        descriptions_by_url.get(image_url),
                        image_url,
                        row["product_id"],
                    ),
                )
            else:
                conn.execute(
                    "UPDATE clockwise.products SET image_url = %s "
                    "WHERE product_id = %s",
                    (image_url, row["product_id"]),
                )
        conn.commit()

    logger.info("Assigned image_url to %d products.", len(rows))
    logger.info("Used %d exclusive brand images.", len(counts))
    for image_url, count in sorted(counts.items()):
        logger.info("  %-55s %d", image_url, count)


if __name__ == "__main__":
    main()
