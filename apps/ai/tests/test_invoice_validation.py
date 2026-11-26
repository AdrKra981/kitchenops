from decimal import Decimal
from uuid import UUID

import pytest

from app.invoices.reference import KnownPrice, KnownSupplier, ReferenceData
from app.invoices.schema import InvoiceExtraction
from app.invoices.validation import (
    check_against_reference,
    check_grounding,
    check_internal_consistency,
    check_required_fields,
)


@pytest.fixture
def invoice() -> InvoiceExtraction:
    return InvoiceExtraction.model_validate(
        {
            "supplier_name": "Example Supplier",
            "supplier_vat_number": "IE12345678",
            "invoice_number": "INV-001",
            "issue_date": "2026-11-07",
            "due_date": None,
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
                    "vat_rate": None,
                },
                {
                    "description": "Cod fillet",
                    "quantity": "5",
                    "unit": "kg",
                    "unit_price": "16.00",
                    "line_total": "80.00",
                    "vat_rate": None,
                },
            ],
        }
    )


def test_consistent_invoice_has_no_problems(invoice):
    assert check_internal_consistency(invoice) == []


@pytest.mark.parametrize("vat_total", ["23.00", "22.98"])
def test_vat_total_on_one_hundred_at_23_percent(invoice, vat_total):
    line = invoice.lines[0]
    invoice.lines = [line]
    line.quantity = Decimal("1")
    line.unit_price = line.line_total = Decimal("100")
    line.vat_rate = Decimal("23")
    invoice.vat_total = Decimal(vat_total)
    invoice.gross_total = invoice.net_total + invoice.vat_total

    problems = check_internal_consistency(invoice)

    if vat_total == "23.00":
        assert problems == []
    else:
        assert len(problems) == 1
        assert "VAT calculated from invoice lines is 23.00, but vat_total is 22.98" in problems[0]


@pytest.mark.parametrize("vat_total", ["2.70", "2.68", "2.72"])
def test_vat_total_within_line_count_tolerance_is_accepted(invoice, vat_total):
    invoice.lines[0].vat_rate = Decimal("13.5")
    invoice.lines[1].vat_rate = Decimal("0")
    invoice.vat_total = Decimal(vat_total)
    invoice.gross_total = invoice.net_total + invoice.vat_total

    assert check_internal_consistency(invoice) == []


def test_vat_total_is_rounded_only_for_display(invoice):
    invoice.lines[0].unit_price = Decimal("10.01")
    invoice.lines[0].line_total = Decimal("20.02")
    invoice.lines[0].vat_rate = Decimal("13.5")
    invoice.lines[1].vat_rate = Decimal("23")
    invoice.net_total = Decimal("100.02")
    invoice.vat_total = Decimal("21.08")
    invoice.gross_total = invoice.net_total + invoice.vat_total

    problems = check_internal_consistency(invoice)

    assert len(problems) == 1
    assert "VAT calculated from invoice lines is 21.10, but vat_total is 21.08" in problems[0]


def test_missing_line_rate_skips_vat_total_but_still_checks_gross(invoice):
    invoice.lines[0].vat_rate = Decimal("13.5")
    invoice.gross_total += Decimal("1")

    problems = check_internal_consistency(invoice)

    assert len(problems) == 1
    assert "gross_total" in problems[0]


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
        supplier=KnownSupplier(UUID(int=1), "Example Supplier", archived=False, country_code="IE"),
        vat_rates={Decimal("0"), Decimal("13.5"), Decimal("23")},
        prices=[
            KnownPrice("Salmon fillet fresh", "kg", "EUR", Decimal("10.00")),
            KnownPrice("Cod fillet", "kg", "EUR", Decimal("16.00")),
        ],
    )


def test_irish_rates_accept_13_5_percent(invoice, reference):
    reference.vat_rates.update({Decimal("4.8"), Decimal("9")})
    invoice.lines[0].vat_rate = Decimal("13.50")
    assert check_against_reference(invoice, reference, Decimal("0.5")) == []


def test_maltese_rates_reject_13_5_percent_and_skip_line_without_rate(invoice, reference):
    reference.supplier.country_code = "MT"
    reference.vat_rates = {Decimal(rate) for rate in ("0", "5", "7", "12", "18")}
    invoice.lines[0].vat_rate = None
    invoice.lines[1].vat_rate = Decimal("13.5")

    assert check_against_reference(invoice, reference, Decimal("0.5")) == [
        "Line 2 'Cod fillet': VAT rate 13.5% is not valid for MT on 2026-11-07. "
        "Valid rates: 0%, 5%, 7%, 12%, 18%"
    ]


def test_no_reference_vat_rates_with_no_line_rates_has_no_problem(invoice, reference):
    reference.vat_rates.clear()

    assert check_against_reference(invoice, reference, Decimal("0.5")) == []


@pytest.mark.parametrize("first_rate", [None, Decimal("23")])
def test_no_reference_vat_rates_reports_one_invoice_problem(invoice, reference, first_rate):
    reference.vat_rates.clear()
    invoice.lines[0].vat_rate = first_rate
    invoice.lines[1].vat_rate = Decimal("0")

    assert check_against_reference(invoice, reference, Decimal("0.5")) == [
        "No VAT rates known for IE on 2026-11-07"
    ]


def test_invalid_line_vat_rates_reported_without_currency(invoice, reference):
    invoice.currency = None
    reference.vat_rates.remove(Decimal("0"))
    invoice.lines[0].vat_rate = Decimal("0")
    invoice.lines[1].vat_rate = Decimal("19")

    assert check_against_reference(invoice, reference, Decimal("0.5")) == [
        "Line 1 'Salmon fillet fresh': VAT rate 0% is not valid for IE on 2026-11-07. Valid rates: 13.5%, 23%",
        "Line 2 'Cod fillet': VAT rate 19% is not valid for IE on 2026-11-07. Valid rates: 13.5%, 23%",
    ]


def test_missing_vat_id_stops_further_checks(invoice, reference):
    invoice.supplier_vat_number = None
    reference.supplier.archived = True
    reference.prices = []

    problems = check_against_reference(invoice, reference, Decimal("0.5"))

    assert len(problems) == 1
    assert "Missing supplier VAT number" in problems[0]


def test_unknown_supplier_reports_one_problem(invoice):
    reference = ReferenceData(supplier=None, prices=[], vat_rates=set())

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


@pytest.mark.parametrize(
    ("description", "product_name"),
    [
        ("Salad\ndressing", "Salad dressing"),
        ("Salad dressing", " SALAD\t DRESSING "),
    ],
)
def test_reference_matching_normalizes_label_whitespace(
    invoice, reference, description, product_name
):
    invoice.lines[0].description = description
    reference.prices[0].product_name = product_name
    invoice.lines[0].unit = " KG\n"
    reference.prices[0].product_unit = " kg "

    assert check_against_reference(invoice, reference, Decimal("0.5")) == []


@pytest.mark.parametrize("field", ["invoice_number", "issue_date", "currency"])
def test_missing_invoice_field_reports_one_problem(invoice, field):
    invoice = InvoiceExtraction.model_validate({**invoice.model_dump(), field: None})

    assert check_required_fields(invoice) == [f"Missing {field}"]


def test_complete_invoice_has_no_missing_fields(invoice):
    assert check_required_fields(invoice) == []


@pytest.mark.parametrize("invoice_number", ["", " \t\n "])
def test_blank_invoice_number_is_missing(invoice, invoice_number):
    invoice.invoice_number = invoice_number

    assert check_required_fields(invoice) == ["Missing invoice_number"]


@pytest.mark.parametrize("field", ["issue_date", "currency"])
def test_missing_price_context_does_not_report_price_problems(invoice, reference, field):
    invoice = InvoiceExtraction.model_validate({**invoice.model_dump(), field: None})
    reference.prices = []

    problems = check_required_fields(invoice)
    problems += check_internal_consistency(invoice)
    problems += check_against_reference(invoice, reference, Decimal("0.5"))

    assert problems == [f"Missing {field}"]


def test_missing_date_and_currency_do_not_report_product_mismatches(invoice, reference):
    invoice = InvoiceExtraction.model_validate(
        {**invoice.model_dump(), "issue_date": None, "currency": None}
    )
    reference.prices = []

    problems = check_required_fields(invoice)
    problems += check_internal_consistency(invoice)
    problems += check_against_reference(invoice, reference, Decimal("0.5"))

    assert problems == ["Missing issue_date", "Missing currency"]


@pytest.fixture
def invoice_text() -> str:
    return (
        "Invoice INV-001\n"
        "VAT ID: IE 1234 5678\n"
        "Salmon fillet fresh 2 kg 10.00\n"
        "Cod fillet 5 kg 16.00"
    )


def test_grounding_accepts_vat_with_spaces_in_source_text(invoice, invoice_text):
    assert check_grounding(invoice, invoice_text) == []


def test_grounding_normalizes_invoice_number_whitespace(invoice, invoice_text):
    text = invoice_text.replace("INV-001", "INV- \t001")

    assert check_grounding(invoice, text) == []


def test_grounding_normalizes_description_case_and_whitespace(invoice, invoice_text):
    text = invoice_text.replace("Salmon fillet fresh", "SALMON \n FILLET\tFRESH")

    assert check_grounding(invoice, text) == []


def test_grounding_accepts_wrapped_extracted_description(invoice, invoice_text):
    invoice.lines[0].description = " SALMON\nfillet\tfresh "

    assert check_grounding(invoice, invoice_text) == []


def test_grounding_reports_fabricated_vat_number(invoice, invoice_text):
    invoice.supplier_vat_number = "IE99999999"

    problems = check_grounding(invoice, invoice_text)

    assert len(problems) == 1
    assert "IE99999999" in problems[0]
    assert "VAT ID" in problems[0]


def test_grounding_reports_fabricated_invoice_number(invoice, invoice_text):
    invoice.invoice_number = "INVENTED-999"

    problems = check_grounding(invoice, invoice_text)

    assert len(problems) == 1
    assert "INVENTED-999" in problems[0]


def test_grounding_rejects_product_description_not_printed_on_invoice(invoice, invoice_text):
    text = invoice_text.replace("Salmon fillet fresh", "Wild salmon portions")

    problems = check_grounding(invoice, text)

    assert len(problems) == 1
    assert "Line 1 'Salmon fillet fresh'" in problems[0]


def test_grounding_skips_null_identifiers(invoice):
    invoice.supplier_vat_number = None
    invoice.invoice_number = None

    assert check_grounding(invoice, "Salmon fillet fresh\nCod fillet") == []


def test_grounding_collects_all_unsupported_values(invoice, invoice_text):
    invoice.supplier_vat_number = "IE99999999"
    invoice.invoice_number = "INVENTED-999"
    invoice.lines[1].description = "Invented product"

    problems = check_grounding(invoice, invoice_text)

    assert len(problems) == 3
