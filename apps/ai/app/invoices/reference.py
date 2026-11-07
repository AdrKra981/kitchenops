from decimal import Decimal
from uuid import UUID
from dataclasses import dataclass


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
    prices: list[KnownPrice]                # prices of this supplier valid on invoice.issue_date