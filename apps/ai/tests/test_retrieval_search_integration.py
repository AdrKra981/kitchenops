import json
import os
from pathlib import Path
from uuid import UUID

import psycopg
import pytest
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout


TENANT_ID = UUID("1783ccb7-1215-5738-80f5-a8c75a1b910e")  # Harbour Bistro Group
QUESTION = "gluten wheat"

pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL")
    and not (Path(__file__).resolve().parents[1] / ".env").is_file(),
    reason="Requires a configured database with ingested regulation data",
)


@pytest.fixture
def retrieval_search(monkeypatch):
    from app.config import get_settings
    from app.retrieval import search

    test_pool = ConnectionPool(
        conninfo=get_settings().database_url,
        open=False,
        min_size=1,
        max_size=1,
        kwargs={"row_factory": dict_row, "connect_timeout": 3},
    )
    try:
        try:
            test_pool.open(wait=True, timeout=3)
            with test_pool.connection(timeout=3) as conn:
                with conn.transaction():
                    conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(TENANT_ID),))
                    view = conn.execute(
                        "SELECT to_regclass('v_document_chunks_search') AS name"
                    ).fetchone()
                    if view["name"] is None:
                        pytest.skip("Document search view has not been migrated")
                    regulations = conn.execute(
                        """
                        SELECT title, embedding::text AS embedding
                        FROM v_document_chunks_search
                        WHERE scope = 'eu' AND title LIKE %s
                          AND content_tsv @@ plainto_tsquery('simple', %s)
                          AND embedding IS NOT NULL
                        LIMIT 1
                        """,
                        ("%1169/2011%", QUESTION),
                    ).fetchall()
                    if not regulations:
                        pytest.skip("EU regulation 1169/2011 with gluten/wheat chunks has not been ingested")
        except (psycopg.OperationalError, PoolTimeout):
            pytest.skip("Requires a reachable PostgreSQL database")

        embed_calls = []

        def fake_embed_query(question):
            embed_calls.append(question)
            return json.loads(regulations[0]["embedding"])

        monkeypatch.setattr(search, "pool", test_pool)
        monkeypatch.setattr(search, "embed_query", fake_embed_query)
        yield search, embed_calls, {row["title"] for row in regulations}
    finally:
        test_pool.close()


def test_harbour_finds_eu_regulation_for_gluten_and_wheat(retrieval_search):
    search, embed_calls, regulation_titles = retrieval_search

    results = search.search_chunks(TENANT_ID, QUESTION)

    assert any(
        row["scope"] == "eu"
        and row["title"] in regulation_titles
        and any(word in row["content"].casefold() for word in ("gluten", "wheat"))
        for row in results
    )
    assert embed_calls == [QUESTION]


def test_search_returns_at_most_limit_chunks(retrieval_search):
    search, embed_calls, _ = retrieval_search

    results = search.search_chunks(TENANT_ID, QUESTION, limit=2)

    assert 0 < len(results) <= 2
    assert embed_calls == [QUESTION]


def test_blank_question_returns_empty_without_embedding(retrieval_search):
    search, embed_calls, _ = retrieval_search

    assert search.search_chunks(TENANT_ID, "   ") == []

    assert embed_calls == []
