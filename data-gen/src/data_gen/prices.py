from decimal import Decimal
from uuid import UUID
from datetime import date
from dataclasses import dataclass

@dataclass
class SupplierPrice:
    id: UUID
    tenant_id: UUID
    supplier_id: UUID
    product_id: UUID
    currency: str
    price: Decimal
    valid_from: date
    valid_until: date | None




    