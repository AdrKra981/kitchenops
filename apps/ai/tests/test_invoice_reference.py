import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from app.invoices.normalize import normalize_vat_number
from app.invoices.reference import load_reference_data
from app.invoices.schema import InvoiceExtraction


# Stable IDs from the synthetic Harbour Bistro Group catalog.
TENANT_ID = UUID("1783ccb7-1215-5738-80f5-a8c75a1b910e")
SUPPLIER_ID = UUID("9950f171-9c74-5f4d-9038-f1e6e30f4dff")


requires_synthetic_data = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL")
    and not (Path(__file__).resolve().parents[1] / ".env").is_file(),
    reason="Requires a configured database with imported synthetic data",
)


@pytest.fixture
def synthetic_connection(client):
    from app.db import pool

    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(TENANT_ID),))
            views = conn.execute(
                """
                SELECT to_regclass('v_invoice_suppliers') AS suppliers,
                       to_regclass('v_invoice_supplier_prices') AS prices
                """
            ).fetchone()
            if views["suppliers"] is None or views["prices"] is None:
                pytest.skip("Invoice validation views have not been migrated")

            supplier = conn.execute(
                "SELECT id FROM v_invoice_suppliers WHERE id = %s", (SUPPLIER_ID,)
            ).fetchone()
            if supplier is None:
                pytest.skip("Synthetic Atlantic Sea Foods supplier has not been imported")
            price = conn.execute(
                """
                SELECT product_id FROM v_invoice_supplier_prices
                WHERE supplier_id = %s AND product_name = 'Salmon'
                """,
                (SUPPLIER_ID,),
            ).fetchone()
            if price is None:
                pytest.skip("Synthetic salmon prices have not been imported")

            yield conn


def _make_invoice(
    issue_date: date | None,
    price: Decimal = Decimal("22.00"),
    currency: str | None = "EUR",
) -> InvoiceExtraction:
    return InvoiceExtraction(
        supplier_name="Atlantic Sea Foods",
        supplier_vat_number="ie 12345678",
        invoice_number="INV-INTEGRATION",
        issue_date=issue_date,
        due_date=None,
        currency=currency,
        net_total=price,
        vat_total=Decimal("0"),
        gross_total=price,
        lines=[
            {
                "description": "Salmon",
                "quantity": Decimal("1"),
                "unit": "kg",
                "unit_price": price,
                "line_total": price,
                "vat_rate": None,
            }
        ],
    )


@requires_synthetic_data
@pytest.mark.parametrize(
    ("issue_date", "expected_price"),
    [
        (date(2026, 2, 15), Decimal("22.00")),
        (date(2026, 3, 15), Decimal("29.70")),
    ],
)
def test_loads_synthetic_salmon_price_for_invoice_date(
    synthetic_connection, issue_date, expected_price
):
    invoice = _make_invoice(issue_date, expected_price)
    ref = load_reference_data(synthetic_connection, invoice)

    assert ref.supplier is not None
    assert ref.supplier.id == SUPPLIER_ID
    assert ref.supplier.name == "Atlantic Sea Foods"
    assert ref.vat_rates == {
        Decimal("23"), Decimal("13.5"), Decimal("9"), Decimal("4.8"), Decimal("0"),
    }
    salmon_prices = [price for price in ref.prices if price.product_name == "Salmon"]
    assert len(salmon_prices) == 1
    assert salmon_prices[0].price == expected_price


@pytest.mark.parametrize(
    ("issue_date", "currency"),
    [(None, "EUR"), (date(2026, 3, 15), None), (None, None)],
)
def test_missing_date_or_currency_keeps_supplier_without_prices(
    monkeypatch, issue_date, currency
):
    invoice = _make_invoice(issue_date, currency=currency)
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    queries = []

    def reference_query(query, params):
        queries.append(query)
        if "FROM v_invoice_vat_rates" in query:
            assert issue_date is not None
            assert params == ("IE", issue_date)
            return SimpleNamespace(fetchall=lambda: [{"rate": Decimal("13.50")}] * 2)
        assert "FROM v_invoice_suppliers" in query
        assert params == ("IE12345678",)
        return SimpleNamespace(
            fetchone=lambda: {
                "id": SUPPLIER_ID,
                "name": "Atlantic Sea Foods",
                "archived": False,
                "country_code": "IE",
            }
        )

    monkeypatch.setattr(cursor, "execute", reference_query)

    ref = load_reference_data(conn, invoice)

    assert ref.supplier is not None
    assert ref.supplier.id == SUPPLIER_ID
    assert ref.prices == []
    assert ref.vat_rates == ({Decimal("13.50")} if issue_date else set())
    assert len(queries) == (2 if issue_date else 1)
    assert all("v_invoice_supplier_prices" not in query for query in queries)


@pytest.mark.parametrize(
    ("vat", "expected"),
    [
        (None, ""),
        (" \t\n ", ""),
        ("IE1234567X", "IE1234567X"),
        ("ie 1234567\t x\n", "IE1234567X"),
    ],
)
def test_normalize_vat_number(vat, expected):
    assert normalize_vat_number(vat) == expected
