"""Agent order scenarios (ADR-016) against Postgres: real fetch_order_inputs under RLS, Laravel replaced by a fake.

Requires infra/checks/agent-scenarios.sql to be loaded; a missing scenario fails instead of passing silently.
"""
import os
from pathlib import Path

import pytest
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from app.evals.agent_scenarios import SCENARIOS, Scenario, compare, run_scenario

requires_db = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL") and not (Path(__file__).resolve().parents[1] / ".env").is_file(),
    reason="Requires a configured database with agent scenarios loaded",
)


@pytest.fixture(scope="module")
def scenario_pool():
    from app.agent import context
    from app.config import get_settings

    test_pool = ConnectionPool(
        conninfo=get_settings().database_url,
        open=False,
        min_size=1,
        max_size=1,
        kwargs={"row_factory": dict_row, "connect_timeout": 3},
    )
    try:
        test_pool.open(wait=True, timeout=3)
    except PoolTimeout:
        test_pool.close()
        pytest.skip("Database not reachable")

    original = context.pool
    context.pool = test_pool
    yield test_pool
    context.pool = original
    test_pool.close()


@requires_db
@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.name)
def test_agent_scenario(scenario_pool, scenario: Scenario):
    assert compare(scenario, run_scenario(scenario)) == []
