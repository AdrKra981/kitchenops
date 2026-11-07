from decimal import Decimal
from uuid import UUID

import pytest

from app.invoices.reference import KnownPrice, KnownSupplier, ReferenceData
from app.invoices.schema import InvoiceExtraction
from app.invoices.validation import check_against_reference, check_internal_consistency


@pytest.fixture
def invoice() -> InvoiceExtraction:
    return InvoiceExtraction.model_validate(
        {
            "supplier_name": "Example Supplier",
            "supplier_vat_number": "IE12345678",
            "invoice_number": "INV-001",
            "issue_date": "2026-11-07",
            "currency": "EUR",
            "net_total": "100.00",
            "vat_total": "20.00",
            "gross_total": "120.00",
            "lines": [
                {
                    "description": "Salmon fillet fresh",
                    "quantity": "2",
                    "unit": "kg",
                    "unit_price": "10.00",
                    "line_total": "20.00",
                },
                {
                    "description": "Cod fillet",
                    "quantity": "5",
                    "unit": "kg",
                    "unit_price": "16.00",
                    "line_total": "80.00",
                },
            ],
        }
    )


def test_consistent_invoice_has_no_problems(invoice):
    assert check_internal_consistency(invoice) == []


def test_incorrect_line_value_reports_one_problem_with_description(invoice):
    invoice.lines[1].unit_price = Decimal("17.00")

    problems = check_internal_consistency(invoice)

    assert len(problems) == 1
    assert invoice.lines[1].description in problems[0]


def test_one_cent_line_difference_is_accepted(invoice):
    invoice.lines[1].line_total += Decimal("0.01")

    assert check_internal_consistency(invoice) == []


def test_net_total_mismatch_reports_problem(invoice):
    invoice.net_total = Decimal("101.00")
    invoice.gross_total = Decimal("121.00")

    problems = check_internal_consistency(invoice)

    assert len(problems) == 1
    assert "net_total" in problems[0]


def test_two_different_errors_report_two_problems(invoice):
    invoice.lines[1].unit_price = Decimal("17.00")
    invoice.gross_total = Decimal("121.00")

    problems = check_internal_consistency(invoice)

    assert len(problems) == 2


@pytest.fixture
def reference() -> ReferenceData:
    return ReferenceData(
        supplier=KnownSupplier(UUID(int=1), "Example Supplier", archived=False),
        prices=[
            KnownPrice("Salmon fillet fresh", "kg", "EUR", Decimal("10.00")),
            KnownPrice("Cod fillet", "kg", "EUR", Decimal("16.00")),
        ],
    )


def test_known_supplier_and_matching_prices_have_no_problems(invoice, reference):
    assert check_against_reference(invoice, reference, Decimal("0.5")) == []


def test_missing_vat_id_stops_further_checks(invoice, reference):
    invoice.supplier_vat_number = None
    reference.supplier.archived = True
    reference.prices = []

    problems = check_against_reference(invoice, reference, Decimal("0.5"))

    assert len(problems) == 1
    assert "Missing supplier VAT number" in problems[0]


def test_unknown_supplier_reports_one_problem(invoice):
    reference = ReferenceData(supplier=None, prices=[])

    problems = check_against_reference(invoice, reference, Decimal("0.5"))

    assert len(problems) == 1
    assert "Unknown supplier" in problems[0]


def test_salmon_price_anomaly_reports_positive_35_percent(invoice, reference):
    invoice.lines[0].unit_price = Decimal("29.70")
    reference.prices[0].price = Decimal("22.00")

    problems = check_against_reference(invoice, reference, Decimal("0.5"))

    assert len(problems) == 1
    assert "Salmon fillet fresh" in problems[0]
    assert "+35.0%" in problems[0]


def test_one_cent_price_difference_within_half_percent_is_accepted(invoice, reference):
    invoice.lines[0].unit_price += Decimal("0.01")

    assert check_against_reference(invoice, reference, Decimal("0.5")) == []


def test_unmatched_description_reports_problem(invoice, reference):
    invoice.lines[0].description = "Unlisted ingredient"

    problems = check_against_reference(invoice, reference, Decimal("0.5"))

    assert len(problems) == 1
    assert "does not match" in problems[0]


def test_uppercase_unit_matches_lowercase_price_list_unit(invoice, reference):
    invoice.lines[0].unit = "KG"

    assert check_against_reference(invoice, reference, Decimal("0.5")) == []
