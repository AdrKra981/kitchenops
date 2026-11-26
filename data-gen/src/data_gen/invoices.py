from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

import numpy as np

from data_gen.catalog import build_catalog
from data_gen.prices import SupplierPrice, build_prices


# Use np.random.default_rng(INVOICE_SEED), independently of the sales generator.
INVOICE_SEED = 20261108
START = date(2026, 1, 1)
END = date(2026, 4, 30)
CENT = Decimal("0.01")
# The insert_reference_vat_rates_for_ie_and_mt migration is the source of truth.
# data-gen runs without the database, so update this subset when those rates change.
VAT_RATES_BY_COUNTRY = {
    "IE": (Decimal("0"), Decimal("13.5"), Decimal("23")),
    "MT": (Decimal("0"), Decimal("5"), Decimal("18")),
}


@dataclass
class InvoiceLineTruth:
    description: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    line_total: Decimal
    vat_rate: Decimal | None


@dataclass
class InvoiceTruth:
    supplier_name: str
    supplier_vat_number: str | None
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    currency: str | None
    net_total: Decimal
    vat_total: Decimal
    gross_total: Decimal
    lines: list[InvoiceLineTruth]


@dataclass
class InvoiceVariant:
    """Printing choices; formatting must not change canonical truth values."""

    vat_with_spaces: bool = False
    missing_number: bool = False
    missing_currency: bool = False
    eu_number_format: bool = False
    narrow_description: bool = False


def build_invoices(
    rng: np.random.Generator, count: int = 30
) -> list[tuple[InvoiceTruth, InvoiceVariant]]:
    """Build invoice truth and printing variants using a dedicated invoice RNG.

    Payment due dates are always present; missing due dates are not covered.
    """
    if count < 0:
        raise ValueError("Invoice count must be non-negative")

    catalog = build_catalog()
    offers_by_supplier = {
        supplier.id: [offer for offer in catalog.offers if offer.supplier.id == supplier.id]
        for supplier in catalog.suppliers
    }
    prices_by_offer: dict[tuple[UUID, UUID], list[SupplierPrice]] = {}
    for price in build_prices(catalog):
        prices_by_offer.setdefault((price.supplier_id, price.product_id), []).append(price)

    invoices: list[tuple[InvoiceTruth, InvoiceVariant]] = []
    for number in range(1, count + 1):
        supplier = catalog.suppliers[int(rng.integers(len(catalog.suppliers)))]
        issue_date = START + timedelta(days=int(rng.integers((END - START).days + 1)))
        variant = InvoiceVariant(
            vat_with_spaces=bool(rng.random() < 0.5),
            missing_number=bool(rng.random() < 0.1),
            missing_currency=bool(rng.random() < 0.1),
            eu_number_format=bool(rng.random() < 0.2),
            narrow_description=bool(rng.random() < 0.2),
        )
        country_rates = VAT_RATES_BY_COUNTRY[supplier.country_code]
        vat_rate = country_rates[int(rng.integers(len(country_rates)))]
        offers = offers_by_supplier[supplier.id]
        # Sample 1-8 distinct products, capped by the supplier's available offers.
        line_count = int(rng.integers(1, min(8, len(offers)) + 1))
        lines: list[InvoiceLineTruth] = []
        currencies: set[str] = set()
        for index in rng.choice(len(offers), size=line_count, replace=False):
            offer = offers[int(index)]
            line_price = next(
                row
                for row in prices_by_offer[(supplier.id, offer.product.id)]
                if row.valid_from <= issue_date
                and (row.valid_to is None or issue_date < row.valid_to)
            )
            currencies.add(line_price.currency)
            quantity = (
                Decimal(int(rng.integers(1, 21)))
                if offer.product.unit == "piece"
                else Decimal(int(rng.integers(2, 41))) / 2
            )
            lines.append(
                InvoiceLineTruth(
                    description=offer.product.name,
                    quantity=quantity,
                    unit=offer.product.unit,
                    unit_price=line_price.price,
                    line_total=(quantity * line_price.price).quantize(CENT, rounding=ROUND_HALF_UP),
                    vat_rate=vat_rate,
                )
            )

        if len(currencies) > 1:
            raise ValueError(f"Invoice for {supplier.name} contains multiple currencies")
        currency = next(iter(currencies))
        net_total = sum((line.line_total for line in lines), Decimal("0.00"))
        vat_total = (net_total * vat_rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        prefix = "".join(word[0] for word in supplier.name.split()).upper()
        invoice = InvoiceTruth(
            supplier_name=supplier.name,
            supplier_vat_number=supplier.vat_number,
            invoice_number=(
                None if variant.missing_number else f"{prefix}-{issue_date:%Y-%m%d}-{number:03d}"
            ),
            issue_date=issue_date,
            due_date=issue_date + timedelta(days=30),
            currency=None if variant.missing_currency else currency,
            net_total=net_total,
            vat_total=vat_total,
            gross_total=net_total + vat_total,
            lines=lines,
        )
        invoices.append((invoice, variant))

    return invoices
