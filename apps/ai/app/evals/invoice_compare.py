from app.invoices.normalize import normalize_label, normalize_vat_number
from app.invoices.schema import InvoiceExtraction


def compare_invoice(truth: InvoiceExtraction, predicted: InvoiceExtraction) -> list[str]:
    """Return incorrect decision fields, using zero-based line indices.

    Compare amounts exactly as Decimals, without the validation tolerance.
    Descriptions and units ignore letter case and whitespace differences.
    Line order matters; supplier name, due date and VAT rates are informational.
    """
    errors: list[str] = []
    if normalize_vat_number(truth.supplier_vat_number) != normalize_vat_number(
        predicted.supplier_vat_number
    ):
        errors.append("supplier_vat_number")

    for field in (
        "invoice_number", "issue_date", "currency", "net_total", "vat_total", "gross_total"
    ):
        if getattr(truth, field) != getattr(predicted, field):
            errors.append(field)

    if len(truth.lines) != len(predicted.lines):
        errors.append("lines.length")
    for index, (expected, actual) in enumerate(zip(truth.lines, predicted.lines)):
        for field in ("description", "unit", "quantity", "unit_price", "line_total"):
            expected_value = getattr(expected, field)
            actual_value = getattr(actual, field)
            if field in ("description", "unit"):
                expected_value = normalize_label(expected_value)
                actual_value = normalize_label(actual_value)
            if expected_value != actual_value:
                errors.append(f"lines[{index}].{field}")
    return errors


def compare_informational_fields(
    truth: InvoiceExtraction, predicted: InvoiceExtraction
) -> list[str]:
    """Compare informational fields separately; normalize supplier name labels."""
    errors: list[str] = []
    if normalize_label(truth.supplier_name) != normalize_label(predicted.supplier_name):
        errors.append("supplier_name")
    if truth.due_date != predicted.due_date:
        errors.append("due_date")
    for index, (expected, actual) in enumerate(zip(truth.lines, predicted.lines)):
        if expected.vat_rate != actual.vat_rate:
            errors.append(f"lines[{index}].vat_rate")
    return errors
