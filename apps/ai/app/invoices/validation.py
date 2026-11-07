from decimal import Decimal

from app.invoices.schema import InvoiceExtraction


def check_internal_consistency(invoice: InvoiceExtraction) -> list[str]:
    """Return human-readable problems; an empty list means the invoice is internally consistent."""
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
