import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.invoices.schema import InvoiceExtraction


@pytest.fixture
def invoice() -> InvoiceExtraction:
    return InvoiceExtraction.model_validate(
        {
            "supplier_name": "Atlantic Sea Foods",
            "supplier_vat_number": "IE12345678",
            "invoice_number": "INV-001",
            "issue_date": "2026-03-15",
            "due_date": None,
            "currency": "EUR",
            "net_total": "22.00",
            "vat_total": "0.00",
            "gross_total": "22.00",
            "lines": [
                {
                    "description": "Salmon",
                    "quantity": "1",
                    "unit": "kg",
                    "unit_price": "22.00",
                    "line_total": "22.00",
                    "vat_rate": None,
                }
            ],
        }
    )


@pytest.mark.parametrize("currency", ["eur", "EURO", ""])
def test_currency_must_be_iso_code_or_null(invoice, currency):
    payload = invoice.model_dump()

    validated = InvoiceExtraction.model_validate({**payload, "currency": None})
    assert validated.currency is None

    with pytest.raises(ValidationError) as error:
        InvoiceExtraction.model_validate({**payload, "currency": currency})

    assert any(problem["loc"] == ("currency",) for problem in error.value.errors())


@pytest.mark.parametrize("amount", ["0.1", "436.40"])
def test_json_number_preserves_decimal_precision(invoice, amount):
    data = invoice.model_dump(mode="json")
    data["net_total"] = "__AMOUNT__"
    payload = json.dumps(data).replace('"__AMOUNT__"', amount, 1)

    assert InvoiceExtraction.model_validate_json(payload).net_total == Decimal(amount)


def test_json_number_with_unsupported_precision_is_rejected(invoice):
    data = invoice.model_dump(mode="json")
    data["net_total"] = "__AMOUNT__"
    payload = json.dumps(data).replace('"__AMOUNT__"', "1234567890.123456789", 1)

    with pytest.raises(ValidationError) as error:
        InvoiceExtraction.model_validate_json(payload)

    assert any(problem["loc"] == ("net_total",) for problem in error.value.errors())


@pytest.mark.parametrize("field", ["net_total", "vat_total", "gross_total"])
@pytest.mark.parametrize("amount", ["1000000000000", "0.001"])
def test_invoice_totals_reject_values_outside_money_limits(invoice, field, amount):
    data = invoice.model_dump(mode="json")
    data[field] = amount

    with pytest.raises(ValidationError) as error:
        InvoiceExtraction.model_validate(data)

    assert any(problem["loc"] == (field,) for problem in error.value.errors())


@pytest.mark.parametrize(
    ("field", "amount"),
    [
        ("quantity", "0"),
        ("quantity", "10000000"),
        ("quantity", "0.0001"),
        ("unit_price", "100000000"),
        ("unit_price", "0.00001"),
        ("line_total", "1000000000000"),
        ("line_total", "0.001"),
        ("vat_rate", "-0.01"),
        ("vat_rate", "100.01"),
        ("vat_rate", "13.555"),
    ],
)
def test_invoice_line_rejects_values_outside_decimal_limits(invoice, field, amount):
    data = invoice.model_dump(mode="json")
    data["lines"][0][field] = amount

    with pytest.raises(ValidationError) as error:
        InvoiceExtraction.model_validate(data)

    assert any(problem["loc"] == ("lines", 0, field) for problem in error.value.errors())


def test_decimal_limits_accept_boundary_values(invoice):
    data = invoice.model_dump(mode="json")
    for field in ("net_total", "vat_total", "gross_total"):
        data[field] = "999999999999.99"
    data["lines"][0].update(
        quantity="9999999.999",
        unit_price="99999999.9999",
        line_total="999999999999.99",
        vat_rate="100.00",
    )

    validated = InvoiceExtraction.model_validate(data)

    assert validated.net_total == Decimal("999999999999.99")
    assert validated.vat_total == validated.net_total
    assert validated.gross_total == validated.net_total
    assert validated.lines[0].quantity == Decimal("9999999.999")
    assert validated.lines[0].unit_price == Decimal("99999999.9999")
    assert validated.lines[0].line_total == validated.net_total
    assert validated.lines[0].vat_rate == Decimal("100.00")


def test_money_accepts_trailing_zeros_beyond_decimal_places_limit(invoice):
    data = invoice.model_dump(mode="json")
    data["net_total"] = "22.000"

    validated = InvoiceExtraction.model_validate(data)

    assert validated.net_total == Decimal("22.00")


def test_quantity_accepts_trailing_zeros_beyond_decimal_places_limit(invoice):
    data = invoice.model_dump(mode="json")
    data["lines"][0]["quantity"] = "1.0000"

    validated = InvoiceExtraction.model_validate(data)

    assert validated.lines[0].quantity == Decimal("1")


@pytest.mark.parametrize("field", ["net_total", "quantity", "unit_price", "vat_rate"])
def test_decimal_json_schema_has_bare_number_string_pattern(field):
    schema = InvoiceExtraction.model_json_schema()
    line_name = schema["properties"]["lines"]["items"]["$ref"].rsplit("/", 1)[-1]
    properties = schema["properties"] if field == "net_total" else schema["$defs"][line_name]["properties"]
    branches = properties[field]["anyOf"]

    assert {"type": "number", "minimum": 0} in branches
    assert {"type": "string", "pattern": r"^\d+(\.\d+)?$"} in branches


def test_vat_rate_json_schema_still_allows_null():
    schema = InvoiceExtraction.model_json_schema()
    line_name = schema["properties"]["lines"]["items"]["$ref"].rsplit("/", 1)[-1]

    assert {"type": "null"} in schema["$defs"][line_name]["properties"]["vat_rate"]["anyOf"]


def test_quantity_with_unit_is_rejected_by_python_validation(invoice):
    data = invoice.model_dump()
    data["lines"][0]["quantity"] = "16.5 l"

    with pytest.raises(ValidationError):
        InvoiceExtraction.model_validate(data)
