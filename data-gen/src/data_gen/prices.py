from data_gen.catalog import Catalog
from data_gen.ids import make_id
from data_gen.catalog import Offer
from decimal import Decimal
from uuid import UUID
from datetime import date
from dataclasses import dataclass

START = date(2026, 1, 1)
ANOMALY_DATE = date(2026, 3, 1)
ANOMALY_FACTOR = Decimal("1.35")

@dataclass
class SupplierPrice:
    id: UUID
    tenant_id: UUID
    supplier_id: UUID
    product_id: UUID
    currency: str
    price: Decimal
    valid_from: date
    valid_to: date | None

def price_row(offer: Offer, price: Decimal, valid_from: date, valid_to: date | None) -> SupplierPrice:
    return SupplierPrice(
        id=make_id("supplier_price", offer.supplier.id, offer.product.id, valid_from),
        tenant_id=offer.supplier.tenant_id,
        supplier_id=offer.supplier.id,
        product_id=offer.product.id,
        currency="EUR",
        price=price.quantize(Decimal("0.0001")),
        valid_from=valid_from,
        valid_to=valid_to,
    )

def build_prices(catalog: Catalog) -> list[SupplierPrice]:
    # --- Check 1: every product used in a recipe has an offer.
    # Set of product ids that some supplier offers.
    offered = {offer.product.id for offer in catalog.offers}
    # Names of products that appear in a recipe but have no offer.
    missing = [
        product.name
        for product in catalog.products
        if product.id not in offered
        and any(line.product_id == product.id for line in catalog.recipe_lines)
    ]
    if missing:
        raise ValueError(f"Products used in recipes without an offer: {missing}")

    prices: list[SupplierPrice] = []

    for offer in catalog.offers:
        # --- Check 2: supplier and product belong to the same tenant (composite FK in the DB).
        assert offer.supplier.tenant_id == offer.product.tenant_id, (
            f"{offer.supplier.name} and {offer.product.name} belong to different tenants"
        )

        base = offer.base_price

        # --- ADR-006 anomaly: salmon from Atlantic Sea Foods +35% from 2026-03-01.
        if offer.product.name == "Salmon" and offer.supplier.name == "Atlantic Sea Foods":
            prices.append(price_row(offer, base, valid_from=START, valid_to=ANOMALY_DATE))
            prices.append(price_row(offer, base * ANOMALY_FACTOR, valid_from=ANOMALY_DATE, valid_to=None))
        else:
            # Every other offer: one open-ended price for the whole period.
            prices.append(price_row(offer, base, valid_from=START, valid_to=None))

    return prices