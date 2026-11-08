from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, WithJsonSchema

# Restrict model output to bare numbers: Qwen emitted quantities such as "16.5 l".
# This changes JSON Schema only; Pydantic still enforces digit, scale and value limits.
_DECIMAL_JSON_SCHEMA = {
    "anyOf": [
        {"type": "number", "minimum": 0},
        {"type": "string", "pattern": r"^\d+(\.\d+)?$"},
    ]
}

# Decimal limits match existing/planned DB columns, turning unsupported precision into rejection.
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2), WithJsonSchema(_DECIMAL_JSON_SCHEMA)]
UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4), WithJsonSchema(_DECIMAL_JSON_SCHEMA)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3), WithJsonSchema(_DECIMAL_JSON_SCHEMA)]
VatRate = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2), WithJsonSchema(_DECIMAL_JSON_SCHEMA)]


# Nullable fields have no defaults: extraction must emit every key, using null for missing values.
class InvoiceLine(BaseModel):
    """One row of the invoice table, exactly as printed on the invoice."""

    description: str
    quantity: Quantity
    unit: str
    unit_price: UnitPrice
    line_total: Money
    vat_rate: VatRate | None


class InvoiceExtraction(BaseModel):
    """The whole invoice. No internal ids and no free-text fields (ADR-005)."""

    supplier_name: str
    supplier_vat_number: str | None
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    currency: str | None = Field(pattern=r"^[A-Z]{3}$")
    net_total: Money
    vat_total: Money
    gross_total: Money
    lines: list[InvoiceLine] = Field(min_length=1)
