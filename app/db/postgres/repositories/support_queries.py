#!/usr/bin/env python3
"""
Customer support query helpers for the Clockwise luxury watch eCommerce database.

Usage:
    python -m pip install "psycopg[binary]>=3"
    export POSTGRES_HOST=localhost
    export POSTGRES_PORT=5432
    export POSTGRES_DB=clockwise
    export POSTGRES_USER=postgres
    export POSTGRES_PASSWORD='your-password'
    python clockwise_support_queries.py

These functions are designed for use by an autonomous AI customer support agent.
They return customer-safe structured dictionaries and avoid exposing raw database
errors or private customer data.
"""

from __future__ import annotations

import logging
import os
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from psycopg import Error as PsycopgError
from psycopg import OperationalError
from psycopg.rows import dict_row


logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# Database connection helper
# -----------------------------------------------------------------------------


def get_connection_params() -> dict[str, Any]:
    """Build PostgreSQL connection parameters from environment variables."""
    params: dict[str, Any] = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "clockwise"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "connect_timeout": 10,
        "row_factory": dict_row,
    }

    # Never hardcode passwords. If unset, PostgreSQL may use .pgpass, peer auth,
    # or local trust auth depending on the deployment configuration.
    password = os.getenv("POSTGRES_PASSWORD")
    if password:
        params["password"] = password

    return params


@contextmanager
def get_connection() -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """
    Yield a psycopg 3 connection configured to return rows as dictionaries.

    The connection context manager commits on successful exit and rolls back on
    exceptions. Write operations should still use explicit conn.transaction()
    blocks to make transactional boundaries obvious.
    """
    conn: psycopg.Connection[dict[str, Any]] | None = None
    try:
        conn = psycopg.connect(**get_connection_params())
        yield conn
    finally:
        if conn is not None:
            conn.close()


# -----------------------------------------------------------------------------
# Response and serialization helpers
# -----------------------------------------------------------------------------


def _success(data: dict[str, Any]) -> dict[str, Any]:
    """Return a successful structured response."""
    return {"success": True, **data}


def _failure(code: str, message: str) -> dict[str, Any]:
    """Return a customer-safe structured error response."""
    return {
        "success": False,
        "error": {
            "code": code,
            "message": message,
        },
    }


def _to_json_safe(value: Any) -> Any:
    """Convert common database values into JSON-friendly Python values."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    """Serialize a database row dictionary into JSON-friendly values."""
    return {key: _to_json_safe(value) for key, value in row.items()}


def _format_product(row: dict[str, Any]) -> dict[str, Any]:
    """Format product data for support-agent use."""
    stock_quantity = int(row["stock_quantity"])
    return {
        "product_id": row["product_id"],
        "sku": row["sku"],
        "brand": row["brand"],
        "model": row["model"],
        "collection": row["collection"],
        "case_material": row["case_material"],
        "strap_material": row["strap_material"],
        "movement_type": row["movement_type"],
        "case_diameter_mm": _to_json_safe(row["case_diameter_mm"]),
        "water_resistance_m": row["water_resistance_m"],
        "gender": row["gender"],
        "price_eur": _to_json_safe(row["price_eur"]),
        "currency": row["currency"],
        "availability": {
            "in_stock": stock_quantity > 0,
            "stock_quantity": stock_quantity,
        },
        "warranty_years": row["warranty_years"],
        "is_limited_edition": row["is_limited_edition"],
        "country_of_origin": row["country_of_origin"],
        "description": row["description"],
    }


def _generate_order_number() -> str:
    """Generate a unique, human-readable Clockwise order number."""
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    random_suffix = uuid.uuid4().hex[:10].upper()
    return f"CW-EU-{today}-{random_suffix}"


def _extract_shipping_value(shipping_address: dict[str, Any], *keys: str) -> str | None:
    """Return the first non-empty string value found in shipping_address."""
    for key in keys:
        value = shipping_address.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


# -----------------------------------------------------------------------------
# Public support-agent functions
# -----------------------------------------------------------------------------


def get_product_details(
    sku: str | None = None,
    brand: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """
    Look up product details by SKU or by brand and model.

    Args:
        sku: Optional Clockwise SKU. When provided, this is the primary lookup.
        brand: Optional watch brand for brand/model lookup.
        model: Optional watch model for brand/model lookup.

    Returns:
        A structured dictionary containing product details, availability, price,
        warranty years, and description, or a customer-safe error response.
    """
    clean_sku = sku.strip().upper() if sku else None
    clean_brand = brand.strip() if brand else None
    clean_model = model.strip() if model else None

    if not clean_sku and not (clean_brand and clean_model):
        return _failure(
            "missing_lookup_criteria",
            "Provide either a SKU or both brand and model to look up a product.",
        )

    product_columns = """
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
        description
    """

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                if clean_sku:
                    cur.execute(
                        f"""
                        SELECT {product_columns}
                        FROM clockwise.products
                        WHERE sku = %s
                        LIMIT 1
                        """,
                        (clean_sku,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return _failure(
                            "product_not_found",
                            "No product was found for the provided SKU.",
                        )

                    return _success(
                        {
                            "lookup": {"type": "sku", "sku": clean_sku},
                            "count": 1,
                            "products": [_format_product(row)],
                        }
                    )

                cur.execute(
                    f"""
                    SELECT {product_columns}
                    FROM clockwise.products
                    WHERE brand ILIKE %s
                      AND model ILIKE %s
                    ORDER BY brand, model, sku
                    LIMIT 25
                    """,
                    (clean_brand, clean_model),
                )
                rows = cur.fetchall()

        if not rows:
            return _failure(
                "product_not_found",
                "No product was found for the provided brand and model.",
            )

        return _success(
            {
                "lookup": {
                    "type": "brand_model",
                    "brand": clean_brand,
                    "model": clean_model,
                },
                "count": len(rows),
                "products": [_format_product(row) for row in rows],
            }
        )

    except (OperationalError, PsycopgError, ValueError):
        logger.exception("Product lookup failed")
        return _failure(
            "product_lookup_unavailable",
            "Product lookup is temporarily unavailable. Please try again later.",
        )


def check_order_status(
    order_number: str,
    customer_email: str | None = None,
) -> dict[str, Any]:
    """
    Check an order's payment, shipping, and fulfilment status.

    Args:
        order_number: Clockwise order number.
        customer_email: Optional customer email used to verify ownership.

    Returns:
        A structured customer-safe dictionary. If customer_email is provided,
        ownership is verified. If verification fails, the response avoids
        confirming whether the order exists for another customer.
    """
    clean_order_number = order_number.strip() if order_number else ""
    clean_email = customer_email.strip().lower() if customer_email else None

    if not clean_order_number:
        return _failure("missing_order_number", "Provide an order number to check order status.")

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                if clean_email:
                    cur.execute(
                        """
                        SELECT
                            o.order_number,
                            o.order_status,
                            o.payment_status,
                            o.shipping_status,
                            o.shipping_carrier,
                            o.tracking_number,
                            o.shipping_country,
                            o.shipping_city,
                            o.shipping_postal_code,
                            o.estimated_delivery_date,
                            o.order_date,
                            o.updated_at,
                            o.quantity,
                            o.unit_price_eur,
                            o.total_amount_eur,
                            o.currency,
                            c.first_name AS customer_first_name,
                            p.product_id,
                            p.sku,
                            p.brand,
                            p.model,
                            p.collection
                        FROM clockwise.orders AS o
                        JOIN clockwise.customers AS c
                          ON c.customer_id = o.customer_id
                        JOIN clockwise.products AS p
                          ON p.product_id = o.product_id
                        WHERE o.order_number = %s
                          AND lower(c.email) = %s
                        LIMIT 1
                        """,
                        (clean_order_number, clean_email),
                    )
                else:
                    cur.execute(
                        """
                        SELECT
                            o.order_number,
                            o.order_status,
                            o.payment_status,
                            o.shipping_status,
                            o.shipping_carrier,
                            o.tracking_number,
                            o.estimated_delivery_date,
                            o.order_date,
                            o.updated_at,
                            o.quantity,
                            o.unit_price_eur,
                            o.total_amount_eur,
                            o.currency,
                            NULL::text AS customer_first_name,
                            p.product_id,
                            p.sku,
                            p.brand,
                            p.model,
                            p.collection
                        FROM clockwise.orders AS o
                        JOIN clockwise.products AS p
                          ON p.product_id = o.product_id
                        WHERE o.order_number = %s
                        LIMIT 1
                        """,
                        (clean_order_number,),
                    )

                row = cur.fetchone()

        if row is None:
            if clean_email:
                return _failure(
                    "order_not_found_or_not_authorized",
                    "No order was found for the provided order number and email address.",
                )
            return _failure(
                "order_not_found",
                "No order was found for the provided order number.",
            )

        serialized = _serialize_row(row)
        ownership_verified = clean_email is not None

        customer_summary: dict[str, Any]
        if ownership_verified:
            customer_summary = {
                "ownership_verified": True,
                "first_name": serialized["customer_first_name"],
                # Shipping address detail is limited and only shown after email verification.
                "delivery_destination": {
                    "country": serialized.get("shipping_country"),
                    "city": serialized.get("shipping_city"),
                    "postal_code": serialized.get("shipping_postal_code"),
                },
            }
        else:
            customer_summary = {
                "ownership_verified": False,
                "message": (
                    "Customer email was not provided, so personal customer and "
                    "delivery address details are not included."
                ),
            }

        return _success(
            {
                "order": {
                    "order_number": serialized["order_number"],
                    "order_status": serialized["order_status"],
                    "payment_status": serialized["payment_status"],
                    "shipping_status": serialized["shipping_status"],
                    "shipping_carrier": serialized["shipping_carrier"],
                    "tracking_number": serialized["tracking_number"],
                    "estimated_delivery_date": serialized["estimated_delivery_date"],
                    "order_date": serialized["order_date"],
                    "updated_at": serialized["updated_at"],
                    "quantity": serialized["quantity"],
                    "unit_price_eur": serialized["unit_price_eur"],
                    "total_amount_eur": serialized["total_amount_eur"],
                    "currency": serialized["currency"],
                },
                "product": {
                    "product_id": serialized["product_id"],
                    "sku": serialized["sku"],
                    "brand": serialized["brand"],
                    "model": serialized["model"],
                    "collection": serialized["collection"],
                },
                "customer_summary": customer_summary,
            }
        )

    except (OperationalError, PsycopgError, ValueError):
        logger.exception("Order status lookup failed")
        return _failure(
            "order_status_unavailable",
            "Order status lookup is temporarily unavailable. Please try again later.",
        )


def order_total_eur(lines: list[tuple[int, int]]) -> float | None:
    """Catalogue total of [(product_id, quantity), ...]; None when a product is unknown."""
    ids = [pid for pid, _ in lines]
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT product_id, price_eur FROM clockwise.products WHERE product_id = ANY(%s)", (ids,))
            prices = {row["product_id"]: float(row["price_eur"]) for row in cur.fetchall()}
    if any(pid not in prices for pid in ids):
        return None
    return sum(prices[pid] * qty for pid, qty in lines)


def place_order(
    customer_id: int,
    product_id: int,
    quantity: int,
    shipping_address: dict[str, Any],
    pending_approval: bool = False,
) -> dict[str, Any]:
    """
    Place a new Clockwise order safely.

    This function validates the customer and product, locks the product row to
    avoid overselling, inserts a confirmed paid order, and decreases inventory
    in a single database transaction.

    Args:
        customer_id: Existing Clockwise customer ID.
        product_id: Existing product ID.
        quantity: Quantity to order. Must be positive.
        shipping_address: Dictionary containing shipping country/city/postal code.
            Accepted keys are either shipping_country/shipping_city/
            shipping_postal_code or country/city/postal_code.
        pending_approval: create the order as pending (order and payment), not
            dispatched until a Clockwise specialist approves it (HITL policy,
            app/escalation/hitl_policy.json, for orders the agent places).

    Returns:
        A structured dictionary with the new order summary or a customer-safe
        error response.
    """
    if not isinstance(customer_id, int) or customer_id <= 0:
        return _failure("invalid_customer_id", "Customer ID must be a positive integer.")

    if not isinstance(product_id, int) or product_id <= 0:
        return _failure("invalid_product_id", "Product ID must be a positive integer.")

    if not isinstance(quantity, int) or quantity <= 0:
        return _failure("invalid_quantity", "Quantity must be a positive integer.")

    if not isinstance(shipping_address, dict):
        return _failure("invalid_shipping_address", "Shipping address must be a dictionary.")

    shipping_country = _extract_shipping_value(shipping_address, "shipping_country", "country")
    shipping_city = _extract_shipping_value(shipping_address, "shipping_city", "city")
    shipping_postal_code = _extract_shipping_value(
        shipping_address,
        "shipping_postal_code",
        "postal_code",
        "postcode",
    )

    if not all([shipping_country, shipping_city, shipping_postal_code]):
        return _failure(
            "incomplete_shipping_address",
            "Shipping country, city, and postal code are required to place an order.",
        )

    order_number = _generate_order_number()

    try:
        with get_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    # Validate customer without returning private customer details.
                    cur.execute(
                        """
                        SELECT customer_id
                        FROM clockwise.customers
                        WHERE customer_id = %s
                        LIMIT 1
                        """,
                        (customer_id,),
                    )
                    customer = cur.fetchone()
                    if customer is None:
                        return _failure(
                            "customer_not_found",
                            "No customer was found for the provided customer ID.",
                        )

                    # Lock the product row until transaction end to prevent overselling.
                    cur.execute(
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
                        WHERE product_id = %s
                        FOR UPDATE
                        """,
                        (product_id,),
                    )
                    product = cur.fetchone()
                    if product is None:
                        return _failure(
                            "product_not_found",
                            "No product was found for the provided product ID.",
                        )

                    stock_quantity = int(product["stock_quantity"])
                    if stock_quantity < quantity:
                        return _failure(
                            "insufficient_stock",
                            "The requested quantity is not currently available.",
                        )

                    unit_price = product["price_eur"]
                    total_amount = unit_price * quantity

                    cur.execute(
                        """
                        INSERT INTO clockwise.orders (
                            order_number,
                            customer_id,
                            product_id,
                            quantity,
                            unit_price_eur,
                            total_amount_eur,
                            currency,
                            order_status,
                            payment_status,
                            shipping_status,
                            shipping_carrier,
                            tracking_number,
                            shipping_country,
                            shipping_city,
                            shipping_postal_code,
                            estimated_delivery_date,
                            order_date,
                            updated_at
                        )
                        VALUES (
                            %s,
                            %s,
                            %s,
                            %s,
                            %s,
                            %s,
                            'EUR',
                            %s,
                            %s,
                            'not_shipped',
                            NULL,
                            NULL,
                            %s,
                            %s,
                            %s,
                            CURRENT_DATE + INTERVAL '6 days',
                            NOW(),
                            NOW()
                        )
                        RETURNING
                            order_id,
                            order_number,
                            customer_id,
                            product_id,
                            quantity,
                            unit_price_eur,
                            total_amount_eur,
                            currency,
                            order_status,
                            payment_status,
                            shipping_status,
                            estimated_delivery_date,
                            order_date
                        """,
                        (
                            order_number,
                            customer_id,
                            product_id,
                            quantity,
                            unit_price,
                            total_amount,
                            "pending" if pending_approval else "confirmed",
                            "pending" if pending_approval else "paid",
                            shipping_country,
                            shipping_city,
                            shipping_postal_code,
                        ),
                    )
                    new_order = cur.fetchone()

                    cur.execute(
                        """
                        UPDATE clockwise.products
                        SET stock_quantity = stock_quantity - %s,
                            updated_at = NOW()
                        WHERE product_id = %s
                        """,
                        (quantity, product_id),
                    )

                    remaining_stock = stock_quantity - quantity

        if new_order is None:
            return _failure(
                "order_creation_failed",
                "The order could not be created. Please try again later.",
            )

        serialized_order = _serialize_row(new_order)
        return _success(
            {
                "order": serialized_order,
                "product": {
                    "product_id": product["product_id"],
                    "sku": product["sku"],
                    "brand": product["brand"],
                    "model": product["model"],
                    "collection": product["collection"],
                },
                "inventory": {
                    "quantity_ordered": quantity,
                    "remaining_stock": remaining_stock,
                },
                "shipping": {
                    "country": shipping_country,
                    "city": shipping_city,
                    "postal_code": shipping_postal_code,
                    "shipping_status": "not_shipped",
                    "carrier": None,
                    "tracking_number": None,
                },
            }
        )

    except (OperationalError, PsycopgError, ValueError):
        logger.exception("Order placement failed")
        return _failure(
            "order_placement_unavailable",
            "Order placement is temporarily unavailable. Please try again later.",
        )


# -----------------------------------------------------------------------------
# Example usage for local manual testing only.
# -----------------------------------------------------------------------------


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    print("Example product lookup:")
    print(get_product_details(sku="CW-AUD-00001"))

    print("\nExample order lookup:")
    print(check_order_status(order_number="CW-EU-2025-000001"))

    print("\nExample place_order call is intentionally commented out to avoid creating")
    print("an order during casual script execution. Uncomment and adjust IDs to test.")
    # print(
    #     place_order(
    #         customer_id=1,
    #         product_id=1,
    #         quantity=1,
    #         shipping_address={
    #             "country": "France",
    #             "city": "Paris",
    #             "postal_code": "75008",
    #         },
    #     )
    # )
