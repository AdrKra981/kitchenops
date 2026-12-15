from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.agent.proposal import Offer, ProductContext
from app.db import pool


def fetch_order_inputs(
    tenant_id: UUID, restaurant_id: UUID, *, as_of: date, window_days: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch usage and prices as of the given date, but stock at its current level.

    A restaurant outside this tenant yields an empty product context under RLS.
    """
    if window_days < 1:
        raise ValueError("window_days must be at least 1")

    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
        usage_rows = conn.execute(
            """
            SELECT product_id, SUM(quantity_used) AS total_usage
            FROM v_agent_product_usage_daily
            WHERE restaurant_id = %s AND sale_date > %s AND sale_date <= %s
            GROUP BY product_id
            ORDER BY product_id
            """,
            (restaurant_id, as_of - timedelta(days=window_days), as_of),
        ).fetchall()
        stock_rows = conn.execute(
            "SELECT product_id, current_stock FROM v_stock_levels WHERE restaurant_id = %s",
            (restaurant_id,),
        ).fetchall()
        offer_rows = conn.execute(
            """
            SELECT sp.supplier_id, sp.product_id, sp.price, sp.currency
            FROM v_invoice_supplier_prices sp
            JOIN v_invoice_suppliers s ON s.id = sp.supplier_id AND s.tenant_id = sp.tenant_id
            WHERE s.archived_at IS NULL AND sp.valid_from <= %s
              AND (sp.valid_to IS NULL OR %s < sp.valid_to)
            ORDER BY sp.product_id, sp.supplier_id, sp.currency
            """,
            (as_of, as_of),
        ).fetchall()
    return usage_rows, stock_rows, offer_rows


def build_product_contexts(
    usage_rows: list[dict[str, Any]],
    stock_rows: list[dict[str, Any]],
    offer_rows: list[dict[str, Any]],
    *,
    window_days: int,
) -> list[ProductContext]:
    if window_days < 1:
        raise ValueError("window_days must be at least 1")

    stock = {row["product_id"]: row["current_stock"] for row in stock_rows}
    offers: dict[UUID, list[Offer]] = defaultdict(list)
    for row in offer_rows:
        offers[row["product_id"]].append(Offer(row["supplier_id"], row["price"], row["currency"]))

    return [
        ProductContext(
            product_id=row["product_id"],
            current_stock=stock.get(row["product_id"], Decimal(0)),
            total_usage=row["total_usage"],
            window_days=window_days,
            offers=tuple(offers[row["product_id"]]),
        )
        for row in usage_rows
    ]
