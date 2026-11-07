from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class InvoiceLine(BaseModel):
    """One row of the invoice table, exactly as printed on the invoice."""

    description: str
    quantity: Decimal = Field(gt=0)
    unit: str
    unit_price: Decimal = Field(ge=0)
    line_total: Decimal = Field(ge=0)
    vat_rate: Decimal | None = None


class InvoiceExtraction(BaseModel):
    """The whole invoice. No internal ids and no free-text fields (ADR-005)."""

    supplier_name: str
    supplier_vat_number: str | None = None
    invoice_number: str
    issue_date: date
    due_date: date | None = None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    net_total: Decimal = Field(ge=0)
    vat_total: Decimal = Field(ge=0)
    gross_total: Decimal = Field(ge=0)
    lines: list[InvoiceLine] = Field(min_length=1)