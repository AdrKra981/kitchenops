import json
from dataclasses import asdict, replace
from decimal import Decimal

import numpy as np
import pytest

from data_gen.invoice_pdf import (
    format_amount,
    format_quantity,
    format_vat_number,
    render_invoice,
    truth_to_json,
)
from data_gen.invoices import INVOICE_SEED, build_invoices


@pytest.fixture
def invoice_pair():
    return build_invoices(np.random.default_rng(INVOICE_SEED), count=1)[0]


@pytest.mark.parametrize(
    ("value", "eu", "expected"),
    [
        ("1234.56", False, "1,234.56"),
        ("1234.56", True, "1.234,56"),
        ("0.5", False, "0.50"),
        ("0.5", True, "0,50"),
        ("1234567.89", False, "1,234,567.89"),
        ("1234567.89", True, "1.234.567,89"),
    ],
)
def test_format_amount(value, eu, expected):
    assert format_amount(Decimal(value), eu) == expected


@pytest.mark.parametrize(
    ("value", "eu", "expected"),
    [
        ("7.500", False, "7.5"),
        ("7.500", True, "7,5"),
        ("10.000", False, "10"),
        ("10.000", True, "10"),
        ("100", False, "100"),
    ],
)
def test_format_quantity(value, eu, expected):
    assert format_quantity(Decimal(value), eu) == expected


@pytest.mark.parametrize(
    ("with_spaces", "expected"),
    [(False, "IE12345678"), (True, "IE 1234 5678")],
)
def test_format_vat_number(with_spaces, expected):
    assert format_vat_number("IE12345678", with_spaces) == expected


def test_truth_json_preserves_values_and_variant(invoice_pair):
    invoice, variant = invoice_pair
    invoice = replace(invoice, invoice_number=None, currency=None)
    variant = replace(variant, missing_number=True, missing_currency=True)
    data = json.loads(truth_to_json(invoice, variant))

    assert set(data) == {"truth", "variant"}
    assert data["variant"] == asdict(variant)
    assert data["truth"]["invoice_number"] is None
    assert data["truth"]["currency"] is None
    assert data["truth"]["issue_date"] == invoice.issue_date.isoformat()
    for field in ("net_total", "vat_total", "gross_total"):
        assert data["truth"][field] == str(getattr(invoice, field))
    for line, serialized in zip(invoice.lines, data["truth"]["lines"], strict=True):
        for field in ("quantity", "unit_price", "line_total", "vat_rate"):
            value = getattr(line, field)
            assert serialized[field] == (None if value is None else str(value))


def test_render_invoice_creates_nonempty_pdf(invoice_pair, tmp_path):
    invoice, variant = invoice_pair
    path = tmp_path / "invoice.pdf"

    render_invoice(invoice, variant, path)

    assert path.stat().st_size > 0
    assert path.read_bytes().startswith(b"%PDF-")


def test_render_invoice_rejects_content_below_bottom_margin(invoice_pair, tmp_path):
    invoice, variant = invoice_pair
    long_line = replace(invoice.lines[0], description="Mixed vegetables " * 30)
    invoice = replace(invoice, lines=[long_line] * 8)
    variant = replace(variant, narrow_description=True)
    path = tmp_path / "overflow.pdf"

    with pytest.raises(ValueError, match="40 pt bottom margin"):
        render_invoice(invoice, variant, path)

    assert not path.exists()
