from datetime import date
from decimal import Decimal

import pytest

from app.evals.invoice_compare import compare_informational_fields, compare_invoice
from app.invoices.schema import InvoiceExtraction, InvoiceLine


@pytest.fixture
def truth():
    return InvoiceExtraction(
        supplier_name="Atlantic Sea Foods", supplier_vat_number="IE12345678",
        invoice_number="INV-001", issue_date=date(2026, 3, 15), due_date=None,
        currency="EUR", net_total=Decimal("60.00"), vat_total=Decimal("0"),
        gross_total=Decimal("60.00"),
        lines=[
            InvoiceLine(description="Salmon", quantity=Decimal("2"), unit="kg",
                        unit_price=Decimal("22"), line_total=Decimal("44"), vat_rate=None),
            InvoiceLine(description="Cod", quantity=Decimal("1"), unit="kg",
                        unit_price=Decimal("16"), line_total=Decimal("16"), vat_rate=None),
        ],
    )


def test_identical_invoices_match(truth):
    assert compare_invoice(truth, truth.model_copy(deep=True)) == []
    assert compare_informational_fields(truth, truth.model_copy(deep=True)) == []


def test_vat_descriptions_and_units_use_requested_normalization(truth):
    predicted = truth.model_copy(deep=True)
    predicted.supplier_vat_number = "ie 1234 5678"
    predicted.lines[0].description = "SALMON"
    predicted.lines[0].unit = "KG"
    predicted.net_total = Decimal("60.0")

    assert compare_invoice(truth, predicted) == []


@pytest.mark.parametrize("description", ["Salad\ndressing", " SALAD\ndressing\t"])
def test_wrapped_labels_match_in_both_comparisons(truth, description):
    truth.lines[0].description = "Salad dressing"
    predicted = truth.model_copy(deep=True)
    predicted.lines[0].description = description
    predicted.lines[0].unit = " KG\n"
    predicted.supplier_name = " ATLANTIC\n SEA\tFOODS "

    assert compare_invoice(truth, predicted) == []
    assert compare_informational_fields(truth, predicted) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("supplier_vat_number", "IE87654321"),
        ("supplier_vat_number", None),
        ("invoice_number", None),
        ("invoice_number", "inv-001"),
        ("invoice_number", " INV-001 "),
        ("issue_date", None),
        ("issue_date", date(2026, 3, 16)),
        ("currency", None),
        ("currency", "USD"),
        ("net_total", Decimal("60.01")),
        ("vat_total", Decimal("0.01")),
        ("gross_total", Decimal("60.01")),
    ],
)
def test_incorrect_decision_field_is_reported(truth, field, value):
    predicted = truth.model_copy(update={field: value})

    assert compare_invoice(truth, predicted) == [field]


def test_missing_values_match_when_both_are_null(truth):
    truth = truth.model_copy(update={
        "supplier_vat_number": None, "invoice_number": None, "issue_date": None, "currency": None,
    })

    assert compare_invoice(truth, truth.model_copy(deep=True)) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("description", "Salmon fillet"),
        ("unit", "piece"),
        ("quantity", Decimal("2.5")),
        ("unit_price", Decimal("22.01")),
        ("line_total", Decimal("44.01")),
    ],
)
def test_incorrect_line_field_is_reported_with_index(truth, field, value):
    predicted = truth.model_copy(deep=True)
    setattr(predicted.lines[1], field, value)

    assert compare_invoice(truth, predicted) == [f"lines[1].{field}"]


@pytest.mark.parametrize("extra_line", [False, True])
def test_line_count_mismatch_is_reported(truth, extra_line):
    lines = truth.lines + [truth.lines[0]] if extra_line else truth.lines[:1]
    predicted = truth.model_copy(update={"lines": lines})

    assert compare_invoice(truth, predicted) == ["lines.length"]


def test_line_order_matters_and_all_errors_are_collected(truth):
    predicted = truth.model_copy(update={"net_total": Decimal("61"), "lines": truth.lines[::-1]})

    assert compare_invoice(truth, predicted) == [
        "net_total",
        "lines[0].description", "lines[0].quantity", "lines[0].unit_price", "lines[0].line_total",
        "lines[1].description", "lines[1].quantity", "lines[1].unit_price", "lines[1].line_total",
    ]


def test_informational_errors_do_not_affect_decision_fields(truth):
    predicted = truth.model_copy(deep=True)
    predicted.supplier_name = "Another Supplier"
    predicted.due_date = date(2026, 4, 15)
    predicted.lines[0].vat_rate = Decimal("13.5")

    assert compare_invoice(truth, predicted) == []
    assert compare_informational_fields(truth, predicted) == [
        "supplier_name", "due_date", "lines[0].vat_rate",
    ]
