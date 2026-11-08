"""Run from apps/ai: uv run python -m scripts.try_invoice_extraction."""

import argparse
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.invoices.llm import ExtractionError, ExtractionUnavailable, extract_invoice
from app.invoices.pdf_text import extract_visible_text
from app.invoices.validation import (
    check_grounding,
    check_internal_consistency,
    check_required_fields,
)


PDF_PATH = Path(__file__).resolve().parents[1] / "docs-local" / "try-invoice-extraction.pdf"


def create_sample_invoice(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Synthetic Atlantic Sea Foods invoice")
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, 790, "INVOICE")
    c.setFont("Helvetica", 11)
    c.drawString(50, 760, "Supplier: Atlantic Sea Foods")
    c.drawString(50, 740, "VAT ID: IE 1234 5678")
    c.drawString(50, 710, "Invoice number: ASF-2026-0315-001")
    c.drawString(50, 690, "Issue date: 2026-03-15")
    c.drawString(50, 670, "Due date: 2026-04-14")
    c.drawString(50, 650, "Currency: EUR")

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, 620, "Description")
    c.drawRightString(315, 620, "Quantity")
    c.drawString(330, 620, "Unit")
    c.drawRightString(425, 620, "Unit price")
    c.drawRightString(505, 620, "Line total")
    c.drawRightString(555, 620, "VAT %")
    c.line(50, 610, 555, 610)

    c.setFont("Helvetica", 10)
    rows = [
        ("Salmon fillet fresh", "12.0", "kg", "29.70", "356.40", "13.5"),
        ("Cod fillet", "5", "kg", "16.00", "80.00", "13.5"),
    ]
    for y, (description, quantity, unit, unit_price, line_total, vat_rate) in zip(
        (590, 565), rows, strict=True
    ):
        c.drawString(50, y, description)
        c.drawRightString(315, y, quantity)
        c.drawString(330, y, unit)
        c.drawRightString(425, y, unit_price)
        c.drawRightString(505, y, line_total)
        c.drawRightString(555, y, vat_rate)

    c.line(50, 545, 555, 545)
    for y, label, amount in (
        (515, "Net total (EUR)", "436.40"),
        (495, "VAT total (EUR)", "58.91"),
        (475, "Gross total (EUR)", "495.31"),
    ):
        c.drawString(390, y, label)
        c.drawRightString(555, y, amount)
    c.save()


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract and validate a synthetic invoice with Ollama.")
    parser.add_argument("--model", default=None, help="Ollama model; defaults to the configured model.")
    args = parser.parse_args()

    create_sample_invoice(PDF_PATH)
    print(f"PDF: {PDF_PATH}")
    text, warnings = extract_visible_text(PDF_PATH)
    print("PDF warnings:", warnings)

    try:
        result = extract_invoice(text, model=args.model)
    except ExtractionUnavailable as exc:
        print(f"Extraction unavailable; retry later: {exc}", file=sys.stderr)
        return 2
    except ExtractionError as exc:
        print(f"Extraction needs review: {exc}", file=sys.stderr)
        return 1

    print(result.invoice.model_dump_json(indent=2))
    print(f"Duration: {result.duration_s:.3f} s")
    print(f"Prompt tokens: {result.prompt_tokens}")
    print(f"Generated tokens: {result.eval_count}")

    checks = {
        "check_required_fields": check_required_fields(result.invoice),
        "check_grounding": check_grounding(result.invoice, text),
        "check_internal_consistency": check_internal_consistency(result.invoice),
    }
    for name, problems in checks.items():
        print(f"{name}: {problems}")
    return 1 if warnings or any(checks.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
