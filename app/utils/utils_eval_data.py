"""
Eval data sampler — pulls randomised but real fixtures from the Clockwise
PostgreSQL database for use as EVAL_VARIABLES in the golden dataset generator.

All functions return plain dicts. Call them from scripts/ — not from the API
or agent path — since they make synchronous blocking DB queries.

Usage:
    from app.utils.utils_eval_data import random_eval_variables, random_shipped_order

    variables = random_eval_variables()          # customer + one order
    scenario  = random_shipped_order()           # order currently in transit
    returnable = random_returnable_order()       # order delivered ≤ 14 days ago
    product    = random_available_product()      # in-stock watch
"""

from __future__ import annotations

import os
from typing import Any

import psycopg
from psycopg.rows import dict_row


# ── DB connection ─────────────────────────────────────────────────────────────

def _conn_params() -> dict[str, Any]:
    params: dict[str, Any] = {
        "host":            os.getenv("POSTGRES_HOST", "localhost"),
        "port":            int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname":          os.getenv("POSTGRES_DB", "clockwise"),
        "user":            os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
        "row_factory":     dict_row,
    }
    pwd = os.getenv("POSTGRES_PASSWORD")
    if pwd:
        params["password"] = pwd
    return params


def _query_one(sql: str, params: tuple = ()) -> dict | None:
    with psycopg.connect(**_conn_params()) as conn:
        return conn.execute(sql, params).fetchone()


# ── Public helpers ─────────────────────────────────────────────────────────────

def random_eval_variables() -> dict[str, str]:
    """
    Returns a filled EVAL_VARIABLES dict by picking a random customer who has at
    least one order, including the actual product on that order so placeholder
    substitution uses real brand/model names rather than hardcoded examples.
    """
    row = _query_one(
        """
        SELECT
            c.first_name,
            c.last_name,
            c.email,
            c.address_line_1,
            c.address_line_2,
            c.city,
            c.postal_code,
            c.country,
            o.order_number,
            o.shipping_city,
            o.shipping_postal_code,
            o.shipping_country,
            p.brand   AS product_brand,
            p.model   AS product_model,
            p.sku     AS product_sku
        FROM clockwise.customers c
        JOIN clockwise.orders   o USING (customer_id)
        JOIN clockwise.products p USING (product_id)
        ORDER BY random()
        LIMIT 1
        """
    )
    if not row:
        raise RuntimeError("No customers with orders found in the database.")

    address_parts = [row["address_line_1"]]
    if row.get("address_line_2"):
        address_parts.append(row["address_line_2"])
    address_parts += [
        row["shipping_city"],
        row["shipping_postal_code"],
        row["shipping_country"],
    ]

    return {
        "ORDER_NUMBER":         row["order_number"],
        "CUSTOMER_EMAIL":       row["email"],
        "CUSTOMER_FIRST_NAME":  row["first_name"],
        "CUSTOMER_LAST_NAME":   row["last_name"],
        "SHIPPING_ADDRESS":     ", ".join(filter(None, address_parts)),
        "PRODUCT_BRAND":        row["product_brand"] or "",
        "PRODUCT_MODEL":        row["product_model"] or "",
        "PRODUCT_SKU":          row["product_sku"]   or "",
    }


def random_shipped_order() -> dict:
    """
    Returns a customer + order currently in transit or out for delivery.
    Useful for order-tracking multi-step test scenarios.
    """
    row = _query_one(
        """
        SELECT
            c.first_name,
            c.last_name,
            c.email,
            o.order_number,
            o.order_status,
            o.shipping_status,
            o.shipping_carrier,
            o.shipping_city,
            o.shipping_country,
            o.estimated_delivery_date
        FROM clockwise.orders o
        JOIN clockwise.customers c USING (customer_id)
        WHERE o.shipping_status IN ('in_transit', 'out_for_delivery', 'label_created')
        ORDER BY random()
        LIMIT 1
        """
    )
    if not row:
        raise RuntimeError("No in-transit orders found.")
    return dict(row)


def random_returnable_order() -> dict:
    """
    Returns a delivered order whose delivery date falls within the 14-day
    return window. Useful for return-eligibility multi-step scenarios.
    """
    row = _query_one(
        """
        SELECT
            c.first_name,
            c.last_name,
            c.email,
            o.order_number,
            o.order_status,
            o.shipping_status,
            o.estimated_delivery_date,
            o.shipping_city,
            o.shipping_country
        FROM clockwise.orders o
        JOIN clockwise.customers c USING (customer_id)
        WHERE o.shipping_status = 'delivered'
          AND o.estimated_delivery_date >= CURRENT_DATE - INTERVAL '14 days'
          AND o.order_status = 'delivered'
        ORDER BY random()
        LIMIT 1
        """
    )
    if not row:
        raise RuntimeError("No orders within the 14-day return window found.")
    return dict(row)


def random_available_product() -> dict:
    """
    Returns a random in-stock product from the catalogue.
    Useful for product-availability simple-query scenarios.
    """
    row = _query_one(
        """
        SELECT
            product_id,
            sku,
            brand,
            model,
            collection,
            price_eur,
            currency,
            stock_quantity
        FROM clockwise.products
        WHERE stock_quantity > 0
        ORDER BY random()
        LIMIT 1
        """
    )
    if not row:
        raise RuntimeError("No available products found.")
    return dict(row)


# ── Convenience: full scenario bundle ─────────────────────────────────────────

def sample_test_scenario() -> dict:
    """
    Returns a single coherent scenario with:
      - eval_variables: ready to paste into EVAL_VARIABLES
      - shipped_order:  an in-transit order for the same or different customer
      - returnable_order: a delivered order within return window
      - available_product: an in-stock watch

    Each fixture is independent — they are not guaranteed to belong to the
    same customer. Use eval_variables for placeholder substitution and the
    others for context when designing question prompts.
    """
    return {
        "eval_variables":    random_eval_variables(),
        "shipped_order":     random_shipped_order(),
        "returnable_order":  random_returnable_order(),
        "available_product": random_available_product(),
    }


# ── CLI: print a sample scenario ──────────────────────────────────────────────

if __name__ == "__main__":
    import json
    from dotenv import load_dotenv
    load_dotenv()

    import decimal, datetime

    def _serialise(obj):
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        if isinstance(obj, (datetime.date, datetime.datetime)):
            return obj.isoformat()
        raise TypeError(f"Not serialisable: {type(obj)}")

    scenario = sample_test_scenario()
    print(json.dumps(scenario, indent=2, default=_serialise))
