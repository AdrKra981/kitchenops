from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import UUID, uuid4

from langgraph.checkpoint.memory import InMemorySaver

from app.agent import graph as agent_graph
from app.agent.api_client import DraftCreated
from app.agent.context import fetch_order_inputs
from app.agent.proposal import SupplierDraft
from app.db import pool


@dataclass(frozen=True)
class Scenario:
    name: str
    tenant_id: UUID
    restaurant_id: UUID
    status: str
    drafts: dict[UUID, dict[UUID, Decimal]]  # supplier_id -> {product_id: quantity}
    unorderable: frozenset[UUID] = frozenset()


# Scenario 1 IDs from infra/checks/agent-scenarios.sql.
SUPPLIER_A = UUID("00000000-0000-0000-0001-000000000201")
SUPPLIER_B = UUID("00000000-0000-0000-0001-000000000202")
SALMON = UUID("00000000-0000-0000-0001-000000000101")
COD = UUID("00000000-0000-0000-0001-000000000102")
POTATOES = UUID("00000000-0000-0000-0001-000000000103")

SCENARIOS: list[Scenario] = [
    Scenario(
        name="01-two-suppliers",
        tenant_id=UUID("00000000-0000-0000-0001-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0001-000000000002"),
        status="awaiting_approval",
        drafts={
            SUPPLIER_A: {SALMON: Decimal("14"), COD: Decimal("21")},
            SUPPLIER_B: {POTATOES: Decimal("35")},
        },
    ),
    Scenario(
        name="02-exact-stock",
        tenant_id=UUID("00000000-0000-0000-0002-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0002-000000000002"),
        status="nothing_to_order",
        drafts={},
    ),
    Scenario(
        name="03-partial-sales-window",
        tenant_id=UUID("00000000-0000-0000-0003-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0003-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0003-000000000201"): {
                UUID("00000000-0000-0000-0003-000000000101"): Decimal("3.5"),
            },
        },
    ),
    Scenario(
        name="04-outside-sales-window",
        tenant_id=UUID("00000000-0000-0000-0004-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0004-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0004-000000000201"): {
                UUID("00000000-0000-0000-0004-000000000101"): Decimal("7"),
            },
        },
    ),
    Scenario(
        name="05-partial-stock",
        tenant_id=UUID("00000000-0000-0000-0005-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0005-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0005-000000000201"): {
                UUID("00000000-0000-0000-0005-000000000101"): Decimal("9"),
            },
        },
    ),
    Scenario(
        name="06-no-offer",
        tenant_id=UUID("00000000-0000-0000-0006-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0006-000000000002"),
        status="needs_attention",
        drafts={},
        unorderable=frozenset({UUID("00000000-0000-0000-0006-000000000101")}),
    ),
    Scenario(
        name="07-cheapest-offer",
        tenant_id=UUID("00000000-0000-0000-0007-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0007-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0007-000000000202"): {
                UUID("00000000-0000-0000-0007-000000000101"): Decimal("14"),
            },
        },
    ),
    Scenario(
        name="08-expired-and-archived",
        tenant_id=UUID("00000000-0000-0000-0008-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0008-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0008-000000000203"): {
                UUID("00000000-0000-0000-0008-000000000101"): Decimal("14"),
            },
        },
    ),
    Scenario(
        name="09-multiple-recipes",
        tenant_id=UUID("00000000-0000-0000-0009-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0009-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0009-000000000201"): {
                UUID("00000000-0000-0000-0009-000000000101"): Decimal("17.5"),
            },
        },
    ),
    Scenario(
        name="10-tenant-isolation",
        tenant_id=UUID("00000000-0000-0000-0010-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0010-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0010-000000000201"): {
                UUID("00000000-0000-0000-0010-000000000101"): Decimal("14"),
            },
        },
    ),
    Scenario(
        name="11-exact-rice-quantity",
        tenant_id=UUID("00000000-0000-0000-0011-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0011-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0011-000000000201"): {
                UUID("00000000-0000-0000-0011-000000000101"): Decimal("8"),
            },
        },
    ),
    Scenario(
        name="12-equal-prices",
        tenant_id=UUID("00000000-0000-0000-0012-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0012-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0012-000000000201"): {
                UUID("00000000-0000-0000-0012-000000000101"): Decimal("14"),
            },
        },
    ),
    Scenario(
        name="13-offer-ends-on-as-of",
        tenant_id=UUID("00000000-0000-0000-0013-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0013-000000000002"),
        status="awaiting_approval",
        drafts={
            UUID("00000000-0000-0000-0013-000000000203"): {
                UUID("00000000-0000-0000-0013-000000000101"): Decimal("14"),
            },
        },
    ),
    Scenario(
        name="14-wrong-currency",
        tenant_id=UUID("00000000-0000-0000-0014-000000000001"),
        restaurant_id=UUID("00000000-0000-0000-0014-000000000002"),
        status="needs_attention",
        drafts={},
        unorderable=frozenset({UUID("00000000-0000-0000-0014-000000000101")}),
    ),
]


def run_scenario(scenario: Scenario) -> Scenario:
    """Run the graph using the caller's open ai_readonly pool."""
    drafts: dict[UUID, dict[UUID, Decimal]] = {}

    # Save the draft locally so the graph can run without calling Laravel.
    def fake_create_draft(client, *, draft: SupplierDraft, **kwargs) -> DraftCreated:
        supplier_id = draft.supplier_id
        if supplier_id in drafts:
            raise ValueError(f"Duplicate draft for supplier {supplier_id}")

        products = {}
        for line in draft.lines:
            if line.product_id in products:
                raise ValueError(f"Duplicate product {line.product_id} for supplier {supplier_id}")
            products[line.product_id] = line.quantity

        drafts[supplier_id] = products
        return DraftCreated(supplier_id, uuid4(), True)

    graph = agent_graph.build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": f"scenario-{scenario.name}"}}
    state: agent_graph.OrderAgentState = {
        "tenant_id": str(scenario.tenant_id),
        "restaurant_id": str(scenario.restaurant_id),
        "currency": "EUR",
        "as_of": "2026-06-30",
        "coverage_days": 7,
        "window_days": 28,
        "proposal": None,
        "outcomes": [],
        "decision": None,
        "result": None,
    }

    usage, _, _ = fetch_order_inputs(
        scenario.tenant_id, scenario.restaurant_id,
        as_of=date.fromisoformat(state["as_of"]), window_days=state["window_days"],
    )
    if not usage:
        raise RuntimeError(f"{scenario.name}: scenario data not loaded or wrong tenant/restaurant")

    with patch.object(agent_graph, "create_draft", fake_create_draft):
        result = graph.invoke(state, config)

    # The graph pauses when a manager needs to approve the drafts.
    if result.get("__interrupt__"):
        status = "awaiting_approval"
    else:
        status = result["result"]

    unorderable = set()
    for product_id in result["proposal"]["unorderable"]:
        unorderable.add(UUID(product_id))

    return Scenario(
        name=scenario.name,
        tenant_id=scenario.tenant_id,
        restaurant_id=scenario.restaurant_id,
        status=status,
        drafts=drafts,
        unorderable=frozenset(unorderable),
    )


def compare(expected: Scenario, actual: Scenario) -> list[str]:
    differences = []
    if expected.status != actual.status:
        differences.append(f"status: expected {expected.status}, got {actual.status}")

    # Check both sides so we also catch unexpected drafts and products.
    for supplier_id in sorted(expected.drafts.keys() | actual.drafts.keys()):
        if supplier_id not in actual.drafts:
            differences.append(f"supplier {supplier_id}: missing draft")
            continue
        if supplier_id not in expected.drafts:
            differences.append(f"supplier {supplier_id}: unexpected draft")
            continue

        expected_products = expected.drafts[supplier_id]
        actual_products = actual.drafts[supplier_id]
        for product_id in sorted(expected_products.keys() | actual_products.keys()):
            label = f"supplier {supplier_id}, product {product_id}"
            if product_id not in actual_products:
                differences.append(f"{label}: missing product")
            elif product_id not in expected_products:
                differences.append(f"{label}: unexpected product")
            elif expected_products[product_id] != actual_products[product_id]:
                differences.append(
                    f"{label}: expected {expected_products[product_id]:f}, got {actual_products[product_id]:f}"
                )

    for product_id in sorted(expected.unorderable - actual.unorderable):
        differences.append(f"unorderable: missing {product_id}")
    for product_id in sorted(actual.unorderable - expected.unorderable):
        differences.append(f"unorderable: unexpected {product_id}")
    return differences


def main() -> int:
    passed = 0
    width = max(len(scenario.name) for scenario in SCENARIOS)
    print(f"{'Scenario':<{width}} | Result | Details")
    try:
        pool.open(wait=True)
    except Exception as error:
        pool.close()
        print(f"{'Database':<{width}} | ERROR  | {error}")
        print(f"0/{len(SCENARIOS)} passed")
        return 1

    try:
        for scenario in SCENARIOS:
            try:
                actual = run_scenario(scenario)
                differences = compare(scenario, actual)
            except Exception as error:
                print(f"{scenario.name:<{width}} | ERROR  | {type(error).__name__}: {error}")
                continue

            if differences:
                print(f"{scenario.name:<{width}} | FAIL   | {differences[0]}")
                for difference in differences[1:]:
                    print(f"{'':<{width}} |        | {difference}")
            else:
                print(f"{scenario.name:<{width}} | PASS   |")
                passed += 1
    finally:
        pool.close()

    print(f"{passed}/{len(SCENARIOS)} passed")
    return 0 if passed == len(SCENARIOS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
