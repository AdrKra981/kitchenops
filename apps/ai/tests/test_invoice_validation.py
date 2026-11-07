from decimal import Decimal

import pytest

from app.invoices.schema import InvoiceExtraction
from app.invoices.validation import check_internal_consistency


@pytest.fixture
def invoice() -> InvoiceExtraction:
    return InvoiceExtraction.model_validate(
        {
            "supplier_name": "Example Supplier",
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
