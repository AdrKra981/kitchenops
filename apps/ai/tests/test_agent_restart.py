"""ADR-004 scenario: the AI service restarts while a run waits for approval.

Two separate pools, checkpointers and compiled graphs stand in for two processes. With PostgresSaver the second
"process" resumes the run from the approval interrupt; with InMemorySaver the run is simply gone.
"""

import os
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from app.agent import graph as agent_graph
from app.agent.api_client import DraftCreated
from app.agent.graph import build_graph

TENANT = "00000000-0000-0000-0000-00000000000a"
SUPPLIER = UUID("00000000-0000-0000-0000-0000000000a1")
PRODUCT = UUID("00000000-0000-0000-0000-000000000001")
ORDER = UUID("11111111-1111-1111-1111-11111111111a")

requires_db = pytest.mark.skipif(
    not os.environ.get("AGENT_DATABASE_URL") and not (Path(__file__).resolve().parents[1] / ".env").is_file(),
    reason="Requires the agent database (kitchenops_agent, schema ai)",
)


def initial_state() -> dict:
    return {
        "tenant_id": TENANT, "restaurant_id": "00000000-0000-0000-0000-00000000000c", "currency": "EUR",
        "as_of": "2026-06-30", "coverage_days": 7, "window_days": 7,
        "proposal": None, "outcomes": [], "decision": None, "result": None,
    }


@pytest.fixture
def fake_world(monkeypatch):
    rows = (
        [{"product_id": PRODUCT, "total_usage": Decimal("14")}],
        [],
        [{"supplier_id": SUPPLIER, "product_id": PRODUCT, "price": Decimal("2.00"), "currency": "EUR"}],
    )
    calls: list[str] = []

    def create_draft(client, *, thread_id, draft, **_):
        calls.append(thread_id)
        return DraftCreated(draft.supplier_id, ORDER, created=True)

    monkeypatch.setattr(agent_graph, "fetch_order_inputs", lambda *a, **k: rows)
    monkeypatch.setattr(agent_graph, "create_draft", create_draft)
    return calls


def open_agent_pool() -> ConnectionPool:
    from app.config import get_settings

    pool = ConnectionPool(
        conninfo=get_settings().agent_database_url,
        open=False,
        min_size=1,
        max_size=1,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row, "connect_timeout": 3},
    )
    try:
        pool.open(wait=True, timeout=3)
    except PoolTimeout:
        pool.close()
        pytest.skip("Agent database not reachable")
    return pool


@requires_db
def test_postgres_checkpointer_survives_restart_while_waiting_for_approval(fake_world):
    thread_id = f"restart-test-{uuid4()}"
    config = {"configurable": {"thread_id": thread_id}}

    first_process = open_agent_pool()
    try:
        saver = PostgresSaver(first_process)
        saver.setup()
        paused = build_graph(saver).invoke(initial_state(), config)
        assert "__interrupt__" in paused
    finally:
        first_process.close()  # the process dies here, with the run waiting for a human

    second_process = open_agent_pool()
    try:
        saver = PostgresSaver(second_process)
        graph = build_graph(saver)
        snapshot = graph.get_state(config)
        assert snapshot.next == ("approval",)
        assert snapshot.values["tenant_id"] == TENANT

        final = graph.invoke(Command(resume={"approved": True, "decided_by": "manager"}), config)

        assert final["result"] == "approved"
        assert final["outcomes"] == [{"supplier_id": str(SUPPLIER), "status": "created", "order_id": str(ORDER)}]
        assert fake_world == [thread_id], "drafts must not be created again after the restart"
    finally:
        PostgresSaver(second_process).delete_thread(thread_id)
        second_process.close()


def test_in_memory_checkpointer_loses_the_run_on_restart(fake_world):
    config = {"configurable": {"thread_id": "restart-in-memory"}}

    paused = build_graph(InMemorySaver()).invoke(initial_state(), config)
    assert "__interrupt__" in paused

    restarted = build_graph(InMemorySaver())
    snapshot = restarted.get_state(config)

    assert snapshot.values == {}
    assert snapshot.next == ()
