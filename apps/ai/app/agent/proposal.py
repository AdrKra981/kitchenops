from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from uuid import UUID


@dataclass(frozen=True)
class Offer:
    supplier_id: UUID
    price: Decimal
    currency: str


@dataclass(frozen=True)
class ProductContext:
    product_id: UUID
    current_stock: Decimal
    total_usage: Decimal
    window_days: int
    offers: tuple[Offer, ...]


@dataclass(frozen=True)
class ProposedLine:
    product_id: UUID
    quantity: Decimal


@dataclass(frozen=True)
class SupplierDraft:
    supplier_id: UUID
    lines: tuple[ProposedLine, ...]


@dataclass(frozen=True)
class Proposal:
    drafts: tuple[SupplierDraft, ...]
    unorderable: tuple[UUID, ...]


def propose_order(products: list[ProductContext], *, coverage_days: int, currency: str) -> Proposal:
    if coverage_days < 1:
        raise ValueError("coverage_days must be at least 1")

    seen_product_ids: set[UUID] = set()
    unorderable: list[UUID] = []
    lines_by_supplier: dict[UUID, list[ProposedLine]] = {}

    for product in products:
        if product.product_id in seen_product_ids:
            raise ValueError(f"Duplicate product_id: {product.product_id}")
        seen_product_ids.add(product.product_id)

        if product.total_usage < 0:
            raise ValueError(f"total_usage must be non-negative for product {product.product_id}")
        if product.window_days < 1:
            raise ValueError("window_days must be at least 1")

        for offer in product.offers:
            if not offer.price.is_finite() or offer.price <= 0:
                raise ValueError(
                    f"Offer price must be finite and positive for product {product.product_id}, "
                    f"supplier {offer.supplier_id}: {offer.price}"
                )

        # Dividing first can round a repeating daily average up by a fraction of a unit.
        needed = product.total_usage * coverage_days / product.window_days - product.current_stock
        if needed <= 0:
            continue

        best_offer = min(
            (offer for offer in product.offers if offer.currency == currency),
            key=lambda offer: (offer.price, str(offer.supplier_id)),
            default=None,
        )
        if best_offer is None:
            unorderable.append(product.product_id)
            continue

        quantity = needed.quantize(Decimal("0.001"), rounding=ROUND_CEILING)
        line = ProposedLine(product.product_id, quantity)
        lines_by_supplier.setdefault(best_offer.supplier_id, []).append(line)

    drafts = tuple(
        SupplierDraft(supplier_id, tuple(sorted(lines, key=lambda line: line.product_id)))
        for supplier_id, lines in sorted(lines_by_supplier.items())
    )
    return Proposal(drafts, tuple(sorted(unorderable)))
