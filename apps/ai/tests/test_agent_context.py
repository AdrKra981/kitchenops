import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from app.agent.context import build_product_contexts, fetch_order_inputs
from app.agent.proposal import Offer, ProductContext

SUPPLIER_A = UUID("00000000-0000-0000-0000-0000000000a1")
SUPPLIER_B = UUID("00000000-0000-0000-0000-0000000000b1")
PRODUCT_1 = UUID("00000000-0000-0000-0000-000000000001")
PRODUCT_2 = UUID("00000000-0000-0000-0000-000000000002")
PRODUCT_3 = UUID("00000000-0000-0000-0000-000000000003")


def usage(product_id: UUID, total: str) -> dict:
    return {"product_id": product_id, "total_usage": Decimal(total)}


def stock(product_id: UUID, quantity: str) -> dict:
    return {"product_id": product_id, "current_stock": Decimal(quantity)}


def offer_row(supplier_id: UUID, product_id: UUID, price: str, currency: str = "EUR") -> dict:
    return {"supplier_id": supplier_id, "product_id": product_id, "price": Decimal(price), "currency": currency}


def test_context_keeps_total_usage_and_full_window_length():
    contexts = build_product_contexts([usage(PRODUCT_1, "56")], [], [], window_days=28)

    assert contexts[0].total_usage == Decimal("56")
    assert contexts[0].window_days == 28


def test_missing_stock_row_means_zero_stock():
    contexts = build_product_contexts([usage(PRODUCT_1, "7")], [], [], window_days=7)

    assert contexts[0].current_stock == Decimal("0")


def test_joins_stock_and_groups_offers_per_product():
    contexts = build_product_contexts(
        [usage(PRODUCT_1, "14"), usage(PRODUCT_2, "7")],
        [stock(PRODUCT_1, "3"), stock(PRODUCT_2, "1")],
        [
            offer_row(SUPPLIER_A, PRODUCT_1, "3.00"),
            offer_row(SUPPLIER_B, PRODUCT_1, "2.50", currency="USD"),
            offer_row(SUPPLIER_B, PRODUCT_2, "1.20"),
        ],
        window_days=7,
    )

    assert contexts == [
        ProductContext(
            PRODUCT_1,
            Decimal("3"),
            Decimal("14"),
            7,
            (Offer(SUPPLIER_A, Decimal("3.00"), "EUR"), Offer(SUPPLIER_B, Decimal("2.50"), "USD")),
        ),
        ProductContext(PRODUCT_2, Decimal("1"), Decimal("7"), 7, (Offer(SUPPLIER_B, Decimal("1.20"), "EUR"),)),
    ]


def test_only_products_with_usage_become_contexts():
    contexts = build_product_contexts(
        [usage(PRODUCT_1, "7")],
        [stock(PRODUCT_1, "1"), stock(PRODUCT_3, "50")],
        [offer_row(SUPPLIER_A, PRODUCT_3, "1.00")],
        window_days=7,
    )

    assert [context.product_id for context in contexts] == [PRODUCT_1]


def test_product_without_offers_gets_empty_tuple():
    contexts = build_product_contexts([usage(PRODUCT_1, "7")], [], [], window_days=7)

    assert contexts[0].offers == ()


@pytest.mark.parametrize("window_days", [0, -7])
def test_window_below_one_day_is_rejected(window_days):
    with pytest.raises(ValueError):
        build_product_contexts([], [], [], window_days=window_days)


# Integration: domain-fixtures.sql (tenant A owns restaurant ...0c with stock of product ...a1, quantity 10).

TENANT_A = UUID("00000000-0000-0000-0000-00000000000a")
TENANT_B = UUID("00000000-0000-0000-0000-00000000000b")
RESTAURANT_A = UUID("00000000-0000-0000-0000-00000000000c")
FIXTURE_PRODUCT_A = UUID("00000000-0000-0000-0000-0000000000a1")

requires_db = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL") and not (Path(__file__).resolve().parents[1] / ".env").is_file(),
    reason="Requires a configured database with domain fixtures",
)


@pytest.fixture
def context_pool(monkeypatch):
    from app.agent import context
    from app.config import get_settings

    test_pool = ConnectionPool(
        conninfo=get_settings().database_url,
        open=False,
        min_size=1,
        max_size=1,
        kwargs={"row_factory": dict_row, "connect_timeout": 3},
    )
    try:
        test_pool.open(wait=True, timeout=3)
    except PoolTimeout:
        test_pool.close()
        pytest.skip("Database not reachable")

    with test_pool.connection() as conn:
        if conn.execute("SELECT to_regclass('v_agent_product_usage_daily') AS name").fetchone()["name"] is None:
            test_pool.close()
            pytest.skip("Agent usage view has not been migrated")

    monkeypatch.setattr(context, "pool", test_pool)
    yield test_pool
    test_pool.close()


@requires_db
def test_fetch_runs_all_three_queries_as_ai_readonly(context_pool):
    usage_rows, stock_rows, offer_rows = fetch_order_inputs(
        TENANT_A, RESTAURANT_A, as_of=date(2026, 6, 30), window_days=28
    )

    assert {"product_id": FIXTURE_PRODUCT_A, "current_stock": Decimal("10.000")} in stock_rows
    assert isinstance(usage_rows, list) and isinstance(offer_rows, list)


@requires_db
def test_restaurant_of_another_tenant_yields_empty_context(context_pool):
    usage_rows, stock_rows, offer_rows = fetch_order_inputs(
        TENANT_B, RESTAURANT_A, as_of=date(2026, 6, 30), window_days=28
    )

    assert usage_rows == []
    assert stock_rows == []
    assert all(row["supplier_id"] != UUID("00000000-0000-0000-0000-0000000000a2") for row in offer_rows)


@requires_db
def test_fetch_rejects_window_below_one_day(context_pool):
    with pytest.raises(ValueError):
        fetch_order_inputs(TENANT_A, RESTAURANT_A, as_of=date(2026, 6, 30), window_days=0)
