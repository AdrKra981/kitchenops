import json
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from data_gen.invoices import INVOICE_SEED, InvoiceTruth, InvoiceVariant, build_invoices


OUTPUT_DIR = Path(__file__).resolve().parents[1] / "output" / "invoices"


def format_amount(value: Decimal, eu: bool) -> str:
    formatted = f"{value:,.2f}"
    return formatted.translate(str.maketrans(",.", ".,")) if eu else formatted


def format_quantity(value: Decimal, eu: bool) -> str:
    formatted = format(value, "f")
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return formatted.replace(".", ",") if eu else formatted


def format_vat_number(vat: str, with_spaces: bool) -> str:
    if not with_spaces:
        return vat
    # Catalog VAT IDs use a two-letter country prefix (IE and MT).
    groups = [vat[:2], *(vat[index:index + 4] for index in range(2, len(vat), 4))]
    return " ".join(groups)


def truth_to_json(invoice: InvoiceTruth, variant: InvoiceVariant) -> str:
    """Serialize canonical truth separately from the choices used to print it."""
    return json.dumps(
        {"truth": asdict(invoice), "variant": asdict(variant)},
        default=str,
        indent=2,
        ensure_ascii=False,
    )


def render_invoice(invoice: InvoiceTruth, variant: InvoiceVariant, path: Path | str) -> None:
    """Print an invoice without changing its canonical values or inferring missing fields."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"Invoice - {invoice.supplier_name}")
    left, right = 44, A4[0] - 44
    eu = variant.eu_number_format

    c.setFont("Helvetica-Bold", 18)
    c.drawString(left, 792, invoice.supplier_name)
    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(right, 792, "INVOICE")
    c.line(left, 773, right, 773)

    details: list[tuple[str, str]] = []
    if invoice.supplier_vat_number is not None:
        details.append(("VAT ID", format_vat_number(invoice.supplier_vat_number, variant.vat_with_spaces)))
    if invoice.invoice_number is not None:
        details.append(("Invoice number", invoice.invoice_number))
    if invoice.issue_date is not None:
        details.append(("Issue date", invoice.issue_date.isoformat()))
    if invoice.due_date is not None:
        details.append(("Due date", invoice.due_date.isoformat()))
    if invoice.currency is not None:
        details.append(("Currency", invoice.currency))

    c.setFont("Helvetica", 10)
    y = 748
    for label, value in details:
        c.drawString(left, y, f"{label}: {value}")
        y -= 18

    y -= 22
    c.setFillGray(0.94)
    c.rect(left, y - 10, right - left, 28, fill=1, stroke=0)
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(left + 8, y, "Description")
    c.drawRightString(290, y, "Quantity")
    c.drawString(306, y, "Unit")
    c.drawRightString(400, y, "Unit price")
    c.drawRightString(490, y, "Line total")
    c.drawRightString(right - 8, y, "VAT %")

    y -= 32
    c.setFont("Helvetica", 10)
    description_width = 60 if variant.narrow_description else 190
    for line in invoice.lines:
        description_lines = simpleSplit(line.description, "Helvetica", 10, description_width)
        for offset, description in enumerate(description_lines):
            c.drawString(left + 8, y - offset * 14, description)
        c.drawRightString(290, y, format_quantity(line.quantity, eu))
        c.drawString(306, y, line.unit)
        c.drawRightString(400, y, format_amount(line.unit_price, eu))
        c.drawRightString(490, y, format_amount(line.line_total, eu))
        if line.vat_rate is not None:
            c.drawRightString(right - 8, y, format_quantity(line.vat_rate, eu))
        y -= max(1, len(description_lines)) * 14 + 14

    c.line(left, y + 4, right, y + 4)
    y -= 22
    for label, amount in (
        ("Net total", invoice.net_total),
        ("VAT total", invoice.vat_total),
        ("Gross total", invoice.gross_total),
    ):
        c.setFont("Helvetica-Bold" if label == "Gross total" else "Helvetica", 11)
        c.drawString(340, y, label)
        c.drawRightString(right - 8, y, format_amount(amount, eu))
        y -= 24

    if y < 40:
        raise ValueError(f"Invoice content exceeds the 40 pt bottom margin (y={y:.1f})")
    c.save()


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    invoices = build_invoices(np.random.default_rng(INVOICE_SEED))
    for number, (invoice, variant) in enumerate(invoices, start=1):
        stem = OUTPUT_DIR / f"invoice-{number:03d}"
        render_invoice(invoice, variant, stem.with_suffix(".pdf"))
        stem.with_suffix(".json").write_text(truth_to_json(invoice, variant), encoding="utf-8")
    print(f"Saved {len(invoices)} invoice PDF/JSON pairs to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
