from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pytest

from data_gen.catalog import build_catalog
from data_gen.invoices import INVOICE_SEED, build_invoices


@pytest.fixture(scope="module")
def invoices():
    return build_invoices(np.random.default_rng(INVOICE_SEED))


@pytest.fixture(scope="module")
def many_invoices():
    return build_invoices(np.random.default_rng(INVOICE_SEED), count=500)


def test_same_seed_produces_identical_invoices(invoices):
    assert len(invoices) == 30
    assert invoices == build_invoices(np.random.default_rng(INVOICE_SEED))


def test_invoice_amounts_are_consistent(many_invoices):
    cent = Decimal("0.01")
    for invoice, _ in many_invoices:
        assert invoice.lines
        for line in invoice.lines:
            expected = (line.quantity * line.unit_price).quantize(cent, rounding=ROUND_HALF_UP)
            assert line.line_total == expected

        assert invoice.net_total == sum(line.line_total for line in invoice.lines)
        assert len({line.vat_rate for line in invoice.lines}) == 1
        expected_vat = (invoice.net_total * invoice.lines[0].vat_rate / 100).quantize(
            cent, rounding=ROUND_HALF_UP
        )
        assert invoice.vat_total == expected_vat
        assert invoice.gross_total == invoice.net_total + invoice.vat_total


def test_line_vat_rates_are_valid_for_supplier_country(many_invoices):
    valid_rates = {
        "IE": {Decimal(rate) for rate in ("0", "4.8", "9", "13.5", "23")},
        "MT": {Decimal(rate) for rate in ("0", "5", "7", "12", "18")},
    }
    supplier_countries = {
        supplier.vat_number: supplier.country_code for supplier in build_catalog().suppliers
    }
    seen_countries = set()
    for invoice, _ in many_invoices:
        country = supplier_countries[invoice.supplier_vat_number]
        seen_countries.add(country)
        for line in invoice.lines:
            assert line.vat_rate in valid_rates[country], (invoice.supplier_name, line.vat_rate)

    assert seen_countries == {"IE", "MT"}


def test_line_descriptions_come_from_catalog(many_invoices):
    product_names = {product.name for product in build_catalog().products}
    for invoice, _ in many_invoices:
        for line in invoice.lines:
            assert line.description in product_names


def test_missing_flags_match_null_truth_fields(many_invoices):
    for invoice, variant in many_invoices:
        assert (invoice.invoice_number is None) == variant.missing_number
        assert (invoice.currency is None) == variant.missing_currency

    assert {variant.missing_number for _, variant in many_invoices} == {False, True}
    assert {variant.missing_currency for _, variant in many_invoices} == {False, True}


def test_salmon_prices_follow_issue_date(many_invoices):
    early_prices = []
    anomaly_prices = []
    for invoice, _ in many_invoices:
        assert invoice.issue_date is not None
        for line in invoice.lines:
            if line.description == "Salmon":
                if invoice.issue_date.month in (1, 2):
                    early_prices.append(line.unit_price)
                elif invoice.issue_date.month >= 3:
                    anomaly_prices.append(line.unit_price)

    assert early_prices, "Expected salmon invoices from January or February"
    assert anomaly_prices, "Expected salmon invoices from March onwards"
    assert all(price == Decimal("22.00") for price in early_prices)
    assert all(price == Decimal("29.70") for price in anomaly_prices)


def test_piece_quantities_are_whole_numbers(many_invoices):
    piece_lines = [
        line
        for invoice, _ in many_invoices
        for line in invoice.lines
        if line.unit == "piece"
    ]

    assert piece_lines, "Expected at least one product measured in pieces"
    assert all(line.quantity == line.quantity.to_integral_value() for line in piece_lines)
