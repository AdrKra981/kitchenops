from decimal import Decimal
from uuid import UUID

import pytest

from app.agent.proposal import Offer, ProductContext, ProposedLine, SupplierDraft, propose_order

SUPPLIER_A = UUID("00000000-0000-0000-0000-0000000000a1")
SUPPLIER_B = UUID("00000000-0000-0000-0000-0000000000b1")
PRODUCT_1 = UUID("00000000-0000-0000-0000-000000000001")
PRODUCT_2 = UUID("00000000-0000-0000-0000-000000000002")
PRODUCT_3 = UUID("00000000-0000-0000-0000-000000000003")


def offer(supplier: UUID, price: str, currency: str = "EUR") -> Offer:
    return Offer(supplier, Decimal(price), currency)


def product(product_id: UUID, stock: str, usage: str, *offers: Offer) -> ProductContext:
    return ProductContext(product_id, Decimal(stock), Decimal(usage), window_days=1, offers=tuple(offers))


def test_orders_the_gap_between_coverage_and_stock():
    proposal = propose_order([product(PRODUCT_1, "4", "2", offer(SUPPLIER_A, "3.00"))], coverage_days=7, currency="EUR")

    assert proposal.drafts == (SupplierDraft(SUPPLIER_A, (ProposedLine(PRODUCT_1, Decimal("10.000")),)),)
    assert proposal.unorderable == ()


@pytest.mark.parametrize("stock", ["14", "20"])
def test_skips_products_with_enough_stock(stock):
    proposal = propose_order([product(PRODUCT_1, stock, "2", offer(SUPPLIER_A, "3.00"))], coverage_days=7, currency="EUR")

    assert proposal.drafts == ()
    assert proposal.unorderable == ()


def test_zero_usage_is_never_ordered():
    proposal = propose_order([product(PRODUCT_1, "0", "0", offer(SUPPLIER_A, "3.00"))], coverage_days=7, currency="EUR")

    assert proposal.drafts == ()


def test_quantity_is_rounded_up_to_three_decimals():
    proposal = propose_order([product(PRODUCT_1, "0", "0.33333", offer(SUPPLIER_A, "3.00"))], coverage_days=1, currency="EUR")

    assert proposal.drafts[0].lines[0].quantity == Decimal("0.334")


def test_repeating_daily_average_does_not_round_up_exact_weekly_need():
    rice = ProductContext(
        product_id=PRODUCT_1,
        current_stock=Decimal("0"),
        total_usage=Decimal("32"),
        window_days=28,
        offers=(offer(SUPPLIER_A, "3.00"),),
    )

    proposal = propose_order([rice], coverage_days=7, currency="EUR")

    assert proposal.drafts[0].lines[0].quantity == Decimal("8.000")


def test_tiny_need_still_orders_the_smallest_unit():
    proposal = propose_order([product(PRODUCT_1, "0.9999", "1", offer(SUPPLIER_A, "3.00"))], coverage_days=1, currency="EUR")

    assert proposal.drafts[0].lines[0].quantity == Decimal("0.001")


def test_negative_stock_increases_the_order():
    proposal = propose_order([product(PRODUCT_1, "-2", "1", offer(SUPPLIER_A, "3.00"))], coverage_days=3, currency="EUR")

    assert proposal.drafts[0].lines[0].quantity == Decimal("5.000")


def test_picks_cheapest_offer_in_order_currency():
    offers = (offer(SUPPLIER_A, "3.00"), offer(SUPPLIER_B, "2.50"), offer(SUPPLIER_A, "1.00", currency="USD"))
    proposal = propose_order([product(PRODUCT_1, "0", "1", *offers)], coverage_days=1, currency="EUR")

    assert [draft.supplier_id for draft in proposal.drafts] == [SUPPLIER_B]


def test_equal_prices_are_broken_by_supplier_id_regardless_of_offer_order():
    forward = product(PRODUCT_1, "0", "1", offer(SUPPLIER_B, "2.00"), offer(SUPPLIER_A, "2.00"))
    backward = product(PRODUCT_1, "0", "1", offer(SUPPLIER_A, "2.00"), offer(SUPPLIER_B, "2.00"))

    assert propose_order([forward], coverage_days=1, currency="EUR") == propose_order([backward], coverage_days=1, currency="EUR")
    assert propose_order([forward], coverage_days=1, currency="EUR").drafts[0].supplier_id == SUPPLIER_A


def test_product_without_offer_in_currency_is_reported_not_dropped():
    products = [
        product(PRODUCT_2, "0", "1", offer(SUPPLIER_A, "3.00", currency="USD")),
        product(PRODUCT_1, "0", "1"),
        product(PRODUCT_3, "0", "1", offer(SUPPLIER_A, "3.00")),
    ]
    proposal = propose_order(products, coverage_days=1, currency="EUR")

    assert proposal.unorderable == (PRODUCT_1, PRODUCT_2)
    assert [line.product_id for line in proposal.drafts[0].lines] == [PRODUCT_3]


def test_product_with_enough_stock_and_no_offer_is_not_unorderable():
    proposal = propose_order([product(PRODUCT_1, "10", "1")], coverage_days=1, currency="EUR")

    assert proposal.unorderable == ()


def test_groups_lines_per_supplier_in_deterministic_order():
    products = [
        product(PRODUCT_3, "0", "1", offer(SUPPLIER_A, "1.00")),
        product(PRODUCT_2, "0", "1", offer(SUPPLIER_B, "1.00")),
        product(PRODUCT_1, "0", "1", offer(SUPPLIER_A, "1.00")),
    ]
    proposal = propose_order(products, coverage_days=1, currency="EUR")

    assert [draft.supplier_id for draft in proposal.drafts] == [SUPPLIER_A, SUPPLIER_B]
    assert [line.product_id for line in proposal.drafts[0].lines] == [PRODUCT_1, PRODUCT_3]
    assert propose_order(list(reversed(products)), coverage_days=1, currency="EUR") == proposal


@pytest.mark.parametrize("coverage_days", [0, -1])
def test_coverage_days_below_one_is_rejected(coverage_days):
    with pytest.raises(ValueError):
        propose_order([], coverage_days=coverage_days, currency="EUR")


def test_negative_usage_is_rejected():
    with pytest.raises(ValueError):
        propose_order([product(PRODUCT_1, "0", "-1", offer(SUPPLIER_A, "1.00"))], coverage_days=1, currency="EUR")


def test_duplicate_product_is_rejected():
    duplicate = product(PRODUCT_1, "0", "1", offer(SUPPLIER_A, "1.00"))

    with pytest.raises(ValueError):
        propose_order([duplicate, duplicate], coverage_days=1, currency="EUR")


@pytest.mark.parametrize("price", ["0", "-1.00"])
def test_non_positive_price_is_rejected(price):
    with pytest.raises(ValueError):
        propose_order([product(PRODUCT_1, "0", "1", offer(SUPPLIER_A, price))], coverage_days=1, currency="EUR")
