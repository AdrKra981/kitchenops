from decimal import Decimal
from uuid import UUID

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent import graph as agent_graph
from app.agent.api_client import ApiConflict, ApiUnavailable, DraftCreated, DraftRejected
from app.agent.graph import build_graph, resume_command

TENANT = "00000000-0000-0000-0000-00000000000a"
RESTAURANT = "00000000-0000-0000-0000-00000000000c"
SUPPLIER_A = UUID("00000000-0000-0000-0000-0000000000a1")
SUPPLIER_B = UUID("00000000-0000-0000-0000-0000000000b1")
PRODUCT_1 = UUID("00000000-0000-0000-0000-000000000001")
PRODUCT_2 = UUID("00000000-0000-0000-0000-000000000002")
PRODUCT_3 = UUID("00000000-0000-0000-0000-000000000003")
ORDER_A = UUID("11111111-1111-1111-1111-11111111111a")
ORDER_B = UUID("11111111-1111-1111-1111-11111111111b")


def initial_state() -> dict:
    return {
        "tenant_id": TENANT,
        "restaurant_id": RESTAURANT,
        "currency": "EUR",
        "as_of": "2026-06-30",
        "coverage_days": 7,
        "window_days": 7,
        "proposal": None,
        "outcomes": [],
        "decision": None,
        "result": None,
    }


def offer(supplier: UUID, product: UUID, price: str, currency: str = "EUR") -> dict:
    return {"supplier_id": supplier, "product_id": product, "price": Decimal(price), "currency": currency}


def inputs(*, needs: bool = True, unorderable: bool = False):
    """PRODUCT_1 → supplier A, PRODUCT_2 → supplier B (14 used in 7 days, stock 0 → order 14); PRODUCT_3 only in USD."""
    usage = [{"product_id": PRODUCT_1, "total_usage": Decimal("14")}, {"product_id": PRODUCT_2, "total_usage": Decimal("14")}]
    if unorderable:
        usage.append({"product_id": PRODUCT_3, "total_usage": Decimal("7")})
    stock = [] if needs else [
        {"product_id": PRODUCT_1, "current_stock": Decimal("100")},
        {"product_id": PRODUCT_2, "current_stock": Decimal("100")},
    ]
    offers = [offer(SUPPLIER_A, PRODUCT_1, "2.00"), offer(SUPPLIER_B, PRODUCT_2, "3.00"), offer(SUPPLIER_A, PRODUCT_3, "1.00", "USD")]
    return usage, stock, offers


class FakeApi:
    """Stands in for create_draft: per supplier either a fixed outcome or an exception; records every call."""

    def __init__(self, responses: dict[UUID, object]):
        self.responses = responses
        self.calls: list[dict] = []

    def __call__(self, client, *, tenant_id, thread_id, restaurant_id, currency, draft, max_attempts, **_):
        self.calls.append({"tenant_id": tenant_id, "thread_id": thread_id, "restaurant_id": restaurant_id,
                           "currency": currency, "draft": draft})
        response = self.responses[draft.supplier_id]
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def run(monkeypatch):
    state = {"inputs": inputs()}
    monkeypatch.setattr(agent_graph, "fetch_order_inputs", lambda *a, **k: state["inputs"])

    def _run(api: FakeApi, thread_id: str = "thread-1", **input_options):
        state["inputs"] = inputs(**input_options)
        monkeypatch.setattr(agent_graph, "create_draft", api)
        graph = build_graph(InMemorySaver())
        config = {"configurable": {"thread_id": thread_id}}
        return graph, config, graph.invoke(initial_state(), config)

    return _run


def both_created() -> FakeApi:
    return FakeApi({SUPPLIER_A: DraftCreated(SUPPLIER_A, ORDER_A, True), SUPPLIER_B: DraftCreated(SUPPLIER_B, ORDER_B, True)})


def test_pauses_for_approval_with_drafts_rejections_and_unorderable(run):
    api = FakeApi({SUPPLIER_A: DraftCreated(SUPPLIER_A, ORDER_A, True),
                   SUPPLIER_B: DraftRejected(SUPPLIER_B, 422, {"message": "Missing supplier prices."})})

    graph, config, result = run(api, unorderable=True)

    payload = result["__interrupt__"][0].value
    assert payload["drafts"] == [{"supplier_id": str(SUPPLIER_A), "status": "created", "order_id": str(ORDER_A)}]
    assert payload["rejected"] == [{"supplier_id": str(SUPPLIER_B), "status": "rejected",
                                    "detail": {"message": "Missing supplier prices."}}]
    assert payload["unorderable"] == [str(PRODUCT_3)]
    assert graph.get_state(config).next == ("approval",)


def test_drafts_are_sent_with_thread_id_from_config_and_quantities_from_proposal(run):
    api = both_created()

    run(api, thread_id="thread-xyz")

    assert {call["thread_id"] for call in api.calls} == {"thread-xyz"}
    assert {call["tenant_id"] for call in api.calls} == {UUID(TENANT)}
    assert [(c["draft"].supplier_id, c["draft"].lines[0].quantity) for c in api.calls] == [
        (SUPPLIER_A, Decimal("14.000")), (SUPPLIER_B, Decimal("14.000"))]


def test_state_holds_only_json_types(run):
    graph, config, _ = run(both_created())

    values = graph.get_state(config).values

    def only_json(value) -> bool:
        if isinstance(value, dict):
            return all(isinstance(k, str) and only_json(v) for k, v in value.items())
        if isinstance(value, list):
            return all(only_json(v) for v in value)
        return value is None or isinstance(value, (str, int, float, bool))

    assert only_json(values)


@pytest.mark.parametrize(("approved", "expected"), [(True, "approved"), (False, "rejected")])
def test_resume_with_decision_finishes_the_run(run, approved, expected):
    graph, config, _ = run(both_created())

    final = graph.invoke(Command(resume={"approved": approved, "decided_by": "user-1"}), config)

    assert final["result"] == expected
    assert final["decision"] == {"approved": approved, "decided_by": "user-1"}
    assert graph.get_state(config).next == ()


def test_resume_does_not_create_drafts_again(run):
    api = both_created()
    graph, config, _ = run(api)

    graph.invoke(Command(resume={"approved": True, "decided_by": "user-1"}), config)

    assert len(api.calls) == 2


def test_nothing_needed_finishes_without_approval_or_api_calls(run):
    api = both_created()

    graph, config, result = run(api, needs=False)

    assert "__interrupt__" not in result
    assert result["result"] == "nothing_to_order"
    assert api.calls == []


def test_all_suppliers_rejected_needs_attention_instead_of_silent_success(run):
    api = FakeApi({SUPPLIER_A: DraftRejected(SUPPLIER_A, 422, "no"), SUPPLIER_B: DraftRejected(SUPPLIER_B, 422, "no")})

    _, _, result = run(api)

    assert "__interrupt__" not in result
    assert result["result"] == "needs_attention"


def test_only_unorderable_products_need_attention(run, monkeypatch):
    usage = [{"product_id": PRODUCT_3, "total_usage": Decimal("7")}]
    offers = [offer(SUPPLIER_A, PRODUCT_3, "1.00", "USD")]
    monkeypatch.setattr(agent_graph, "fetch_order_inputs", lambda *a, **k: (usage, [], offers))
    monkeypatch.setattr(agent_graph, "create_draft", both_created())
    graph = build_graph(InMemorySaver())

    result = graph.invoke(initial_state(), {"configurable": {"thread_id": "t"}})

    assert result["result"] == "needs_attention"


def test_conflict_fails_the_run(run):
    api = FakeApi({SUPPLIER_A: ApiConflict("409"), SUPPLIER_B: DraftCreated(SUPPLIER_B, ORDER_B, True)})

    with pytest.raises(ApiConflict):
        run(api)


def test_partial_write_is_recovered_by_rerunning_create_drafts_on_the_same_thread(run, monkeypatch):
    api = FakeApi({SUPPLIER_A: DraftCreated(SUPPLIER_A, ORDER_A, True), SUPPLIER_B: ApiUnavailable("down")})
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "thread-partial"}}
    monkeypatch.setattr(agent_graph, "create_draft", api)

    with pytest.raises(ApiUnavailable):
        graph.invoke(initial_state(), config)
    assert graph.get_state(config).next == ("create_drafts",)

    # Laravel kept supplier A's draft; on retry the endpoint answers 200 for it (idempotency key).
    api.responses = {SUPPLIER_A: DraftCreated(SUPPLIER_A, ORDER_A, False), SUPPLIER_B: DraftCreated(SUPPLIER_B, ORDER_B, True)}
    result = graph.invoke(None, config)

    assert [d["status"] for d in result["__interrupt__"][0].value["drafts"]] == ["existing", "created"]
    assert [c["thread_id"] for c in api.calls] == ["thread-partial"] * 4


def test_invalid_decision_is_rejected_in_finalize_as_last_line_of_defence(run):
    graph, config, _ = run(both_created())

    with pytest.raises(ValueError):
        graph.invoke(Command(resume={"approved": "yes"}), config)


def test_invalid_resume_leaves_approval_pending_for_correction(run):
    graph, config, _ = run(both_created())
    checkpoint = graph.get_state(config)

    for decision in ({"approved": "false", "decided_by": "user-1"}, {"approved": True, "decided_by": " "}):
        with pytest.raises(ValueError):
            graph.invoke(resume_command(decision), config)
        assert graph.get_state(config).config == checkpoint.config

    final = graph.invoke(resume_command({"approved": False, "decided_by": "user-1"}), config)
    assert final["result"] == "rejected"
