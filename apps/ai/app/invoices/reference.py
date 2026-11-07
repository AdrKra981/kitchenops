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


def load_reference_data(conn: psycopg.Connection, invoice: InvoiceExtraction) -> ReferenceData:
    """Load the supplier and applicable prices through RLS-protected views.

    The caller must set app.tenant_id locally in its transaction.
    Prices are not queried when the invoice date or currency is unknown.
    """
    vat = normalize_vat_number(invoice.supplier_vat_number)
    if not vat:
        return ReferenceData(supplier=None, prices=[])

    with conn.cursor(row_factory=dict_row) as cursor:
        supplier_row = cursor.execute(
            """
            SELECT id, name, archived_at IS NOT NULL AS archived
            FROM v_invoice_suppliers WHERE vat_number = %s
            """,
            (vat,),
        ).fetchone()
        if supplier_row is None:
            return ReferenceData(supplier=None, prices=[])

        supplier = KnownSupplier(**supplier_row)
        if invoice.issue_date is None or invoice.currency is None:
            return ReferenceData(supplier=supplier, prices=[])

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
        prices=[KnownPrice(**row) for row in price_rows],
    )
