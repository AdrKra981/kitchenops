from decimal import Decimal

from app.invoices.normalize import normalize_label, normalize_vat_number
from app.invoices.reference import KnownPrice, ReferenceData
from app.invoices.schema import InvoiceExtraction


def check_required_fields(invoice: InvoiceExtraction) -> list[str]:
    """Report a missing invoice number, issue date or currency."""
    problems: list[str] = []
    if invoice.invoice_number is None or not invoice.invoice_number.strip():
        problems.append("Missing invoice_number")
    if invoice.issue_date is None:
        problems.append("Missing issue_date")
    if invoice.currency is None:
        problems.append("Missing currency")
    return problems


def check_grounding(invoice: InvoiceExtraction, text: str) -> list[str]:
    """Check that extracted identifiers and line descriptions appear in the source text.

    Substring checks are weak for short values such as "1", which may occur elsewhere.
    Null identifiers are skipped because missing fields are reported separately.
    Messages contain untrusted invoice text: escape them when displaying and never pass them to an LLM.
    """
    problems: list[str] = []
    vat = normalize_vat_number(invoice.supplier_vat_number)
    if vat and vat not in normalize_vat_number(text):
        problems.append(
            f"Supplier VAT ID '{invoice.supplier_vat_number}' was not found in the invoice text"
        )

    normalized_text = normalize_label(text)
    invoice_number = "".join((invoice.invoice_number or "").casefold().split())
    if invoice_number and invoice_number not in normalized_text.replace(" ", ""):
        problems.append(
            f"Invoice number '{invoice.invoice_number}' was not found in the invoice text"
        )

    for index, line in enumerate(invoice.lines, start=1):
        description = normalize_label(line.description)
        if not description or description not in normalized_text:
            problems.append(
                f"Line {index} '{line.description}': description was not found in the invoice text"
            )

    return problems


def check_internal_consistency(invoice: InvoiceExtraction) -> list[str]:
    """Return human-readable problems with line amounts and invoice totals.

    Skip the VAT total check if any invoice line has no VAT rate.
    Messages contain untrusted invoice text: escape them when displaying and never pass them to an LLM.
    """
    problems: list[str] = []

    tolerance = Decimal("0.01")

    for index, line in enumerate(invoice.lines, start=1):
        expected = line.quantity * line.unit_price
        difference = abs(expected - line.line_total)
        if difference > tolerance:
            problems.append(
                f"Line {index} '{line.description}': "
                f"{line.quantity} × {line.unit_price} = {expected}, "
                f"but line_total is {line.line_total} "
                f"(difference: {difference}, tolerance: {tolerance})"
            )

    total_tolerance = tolerance * len(invoice.lines)
    lines_total = sum((line.line_total for line in invoice.lines), Decimal("0"))
    difference = abs(lines_total - invoice.net_total)
    if difference > total_tolerance:
        problems.append(
            f"Sum of line_total values is {lines_total}, "
            f"but net_total is {invoice.net_total} "
            f"(difference: {difference}, tolerance: {total_tolerance})"
        )

    if all(line.vat_rate is not None for line in invoice.lines):
        expected_vat = sum(
            (line.line_total * line.vat_rate / 100 for line in invoice.lines),
            Decimal("0"),
        )
        difference = abs(expected_vat - invoice.vat_total)
        if difference > total_tolerance:
            problems.append(
                f"VAT calculated from invoice lines is {expected_vat:.2f}, "
                f"but vat_total is {invoice.vat_total} "
                f"(difference: {difference}, tolerance: {total_tolerance})"
            )

    expected_gross = invoice.net_total + invoice.vat_total
    difference = abs(expected_gross - invoice.gross_total)
    if difference > total_tolerance:
        problems.append(
            f"net_total {invoice.net_total} + vat_total {invoice.vat_total} "
            f"= {expected_gross}, but gross_total is {invoice.gross_total} "
            f"(difference: {difference}, tolerance: {total_tolerance})"
        )

    return problems


def check_against_reference(
    invoice: InvoiceExtraction,
    ref: ReferenceData,
    price_tolerance_pct: Decimal,
) -> list[str]:
    """Check the supplier and compare invoice lines with VAT rates and prices.

    VAT checks require the issue date. Price checks also require the currency.
    Report missing reference VAT rates once, and only if a line specifies a rate.

    Messages contain untrusted invoice text: escape them when displaying and never pass them to an LLM.
    """
    if not price_tolerance_pct.is_finite() or price_tolerance_pct < 0:
        raise ValueError("price_tolerance_pct must be finite and nonnegative")

    if not normalize_vat_number(invoice.supplier_vat_number):
        return ["Missing supplier VAT number; cannot identify the supplier"]
    if ref.supplier is None:
        return [f"Unknown supplier with VAT ID '{invoice.supplier_vat_number}'"]

    problems: list[str] = []
    if ref.supplier.archived:
        problems.append(f"Supplier '{ref.supplier.name}' is archived")

    if invoice.issue_date is None:
        return problems

    country = ref.supplier.country_code
    if not ref.vat_rates:
        if any(line.vat_rate is not None for line in invoice.lines):
            problems.append(f"No VAT rates known for {country} on {invoice.issue_date}")
    else:
        valid_rates = ", ".join(f"{rate}%" for rate in sorted(ref.vat_rates))
        for index, line in enumerate(invoice.lines, start=1):
            if line.vat_rate is not None and line.vat_rate not in ref.vat_rates:
                problems.append(
                    f"Line {index} '{line.description}': VAT rate {line.vat_rate}% is not valid for {country} "
                    f"on {invoice.issue_date}. Valid rates: {valid_rates}"
                )

    if invoice.currency is None:
        return problems

    prices_by_name: dict[str, list[KnownPrice]] = {}
    for price in ref.prices:
        prices_by_name.setdefault(normalize_label(price.product_name), []).append(price)

    for index, line in enumerate(invoice.lines, start=1):
        label = f"Line {index} '{line.description}'"
        matches = prices_by_name.get(normalize_label(line.description), [])
        if not matches:
            problems.append(f"{label}: does not match any product in the price list")
            continue
        if len(matches) > 1:
            problems.append(f"{label}: matches multiple products in the price list; cannot choose unambiguously")
            continue

        price = matches[0]
        unit_matches = normalize_label(line.unit) == normalize_label(price.product_unit)
        if not unit_matches:
            problems.append(
                f"{label}: unit '{line.unit}' does not match price list unit '{price.product_unit}'"
            )
        if invoice.currency != price.currency:
            problems.append(
                f"{label}: currency '{invoice.currency}' does not match price list currency '{price.currency}'"
            )
        if not unit_matches or invoice.currency != price.currency:
            continue

        difference = line.unit_price - price.price
        if abs(difference) * Decimal("100") > price.price * price_tolerance_pct:
            # supplier_prices_price_positive guarantees that the reference price is > 0.
            difference_pct = difference / price.price * Decimal("100")
            problems.append(
                f"{label}: unit_price {line.unit_price} differs from price list price "
                f"{price.price} by {difference} ({difference_pct:+.1f}%), "
                f"exceeding tolerance {price_tolerance_pct}%"
            )

    return problems
