from decimal import Decimal

from app.invoices.reference import KnownPrice, ReferenceData
from app.invoices.schema import InvoiceExtraction


def check_internal_consistency(invoice: InvoiceExtraction) -> list[str]:
    """Return human-readable problems; an empty list means the invoice is internally consistent.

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
    """Check supplier and invoice lines against prices valid on the invoice date.

    Messages contain untrusted invoice text: escape them when displaying and never pass them to an LLM.
    """
    if not price_tolerance_pct.is_finite() or price_tolerance_pct < 0:
        raise ValueError("price_tolerance_pct must be finite and nonnegative")

    if not invoice.supplier_vat_number or not invoice.supplier_vat_number.strip():
        return ["Missing supplier VAT number; cannot identify the supplier"]
    if ref.supplier is None:
        return [f"Unknown supplier with VAT ID '{invoice.supplier_vat_number}'"]

    problems: list[str] = []
    if ref.supplier.archived:
        problems.append(f"Supplier '{ref.supplier.name}' is archived")

    prices_by_name: dict[str, list[KnownPrice]] = {}
    for price in ref.prices:
        prices_by_name.setdefault(price.product_name.casefold(), []).append(price)

    for index, line in enumerate(invoice.lines, start=1):
        label = f"Line {index} '{line.description}'"
        matches = prices_by_name.get(line.description.casefold(), [])
        if not matches:
            problems.append(f"{label}: does not match any product in the price list")
            continue
        if len(matches) > 1:
            problems.append(f"{label}: matches multiple products in the price list; cannot choose unambiguously")
            continue

        price = matches[0]
        unit_matches = line.unit.casefold() == price.product_unit.casefold()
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
