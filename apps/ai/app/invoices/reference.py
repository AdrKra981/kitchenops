from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from app.invoices.normalize import normalize_vat_number
from app.invoices.schema import InvoiceExtraction


@dataclass
class KnownSupplier:
    id: UUID
    name: str
    archived: bool
    country_code: str


@dataclass
class KnownPrice:
    product_name: str
    product_unit: str
    currency: str
    price: Decimal


@dataclass
class ReferenceData:
    supplier: KnownSupplier | None          # None = VAT number not found for this tenant
    prices: list[KnownPrice]                # empty when issue_date or currency is unknown
    vat_rates: set[Decimal]                 # empty when issue_date is unknown or no rates exist for the supplier's country on that date


def load_reference_data(conn: psycopg.Connection, invoice: InvoiceExtraction) -> ReferenceData:
    """Load the supplier, applicable VAT rates and prices through database views.

    The caller must set app.tenant_id locally in its transaction.
    For a known supplier, VAT rates require only the invoice date.
    Prices are not queried when the invoice date or currency is unknown.
    """
    vat = normalize_vat_number(invoice.supplier_vat_number)
    if not vat:
        return ReferenceData(supplier=None, prices=[], vat_rates=set())

    with conn.cursor(row_factory=dict_row) as cursor:
        supplier_row = cursor.execute(
            """
            SELECT id, name, archived_at IS NOT NULL AS archived, country_code
            FROM v_invoice_suppliers WHERE vat_number = %s
            """,
            (vat,),
        ).fetchone()
        if supplier_row is None:
            return ReferenceData(supplier=None, prices=[], vat_rates=set())

        supplier = KnownSupplier(**supplier_row)
        if invoice.issue_date is None:
            return ReferenceData(supplier=supplier, prices=[], vat_rates=set())

        vat_rates_rows = cursor.execute(
            """
            SELECT rate
            FROM v_invoice_vat_rates
            WHERE country_code = %s
              AND daterange(valid_from, valid_to, '[)') @> %s::date
            """,
            (supplier.country_code, invoice.issue_date),
        ).fetchall()
        vat_rates = {row["rate"] for row in vat_rates_rows}
        if invoice.currency is None:
            return ReferenceData(supplier=supplier, prices=[], vat_rates=vat_rates)

        price_rows = cursor.execute(
            """
            SELECT product_name, product_unit, currency, price
            FROM v_invoice_supplier_prices
            WHERE supplier_id = %s
              AND daterange(valid_from, valid_to, '[)') @> %s::date
            """,
            (supplier.id, invoice.issue_date),
        ).fetchall()

    return ReferenceData(
        supplier=supplier,
        vat_rates=vat_rates,
        prices=[KnownPrice(**row) for row in price_rows],
    )
