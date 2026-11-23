from unittest.mock import MagicMock, Mock
from uuid import UUID

import pytest

from app.retrieval import search


def test_search_chunks_uses_one_tenant_transaction_and_preserves_rrf_order(monkeypatch):
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    monkeypatch.setattr(search, "pool", pool)
    tenant_id = UUID(int=100)
    question = "How should fish be stored?"
    embedding = [0.1, 0.2]
    ids = [UUID(int=index) for index in range(1, 7)]
    expected_ids = [ids[1], ids[2], ids[0], ids[3], ids[4]]
    unordered_rows = [
        {"id": chunk_id, "content": f"Chunk {chunk_id}", "title": "Food safety",
         "source_url": None, "scope": "eu"}
        for chunk_id in expected_ids[::-1]
    ]
    conn.execute.return_value.fetchall.return_value = unordered_rows

    def embed(text):
        pool.connection.assert_not_called()
        conn.transaction.assert_not_called()
        conn.execute.assert_not_called()
        return embedding

    def vector(conn_arg, embedding_arg, limit):
        conn.transaction.return_value.__enter__.assert_called_once()
        conn.execute.assert_called_once_with(
            "SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),)
        )
        return ids
    embed_query = Mock(side_effect=embed)
    vector_search = Mock(side_effect=vector)
    text_search = Mock(return_value=ids[1:] + ids[:1])
    monkeypatch.setattr(search, "embed_query", embed_query)
    monkeypatch.setattr(search, "vector_search", vector_search)
    monkeypatch.setattr(search, "text_search", text_search)

    result = search.search_chunks(tenant_id, question)

    pool.connection.assert_called_once_with()
    conn.transaction.assert_called_once_with()
    conn.transaction.return_value.__exit__.assert_called_once()
    embed_query.assert_called_once_with(question)
    vector_search.assert_called_once_with(conn, embedding, 20)
    text_search.assert_called_once_with(conn, question, 20)
    assert conn.execute.call_count == 2
    query, parameters = conn.execute.call_args.args
    assert "WHERE id = ANY(%s)" in query
    assert parameters == (expected_ids,)
    assert result == unordered_rows[::-1]


def test_search_chunks_skips_detail_query_when_both_rankings_are_empty(monkeypatch):
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    monkeypatch.setattr(search, "pool", pool)
    monkeypatch.setattr(search, "embed_query", lambda question: [0.1, 0.2])
    monkeypatch.setattr(search, "vector_search", lambda conn, embedding, limit: [])
    monkeypatch.setattr(search, "text_search", lambda conn, question, limit: [])
    tenant_id = UUID(int=100)

    assert search.search_chunks(tenant_id, "Unknown words") == []

    conn.execute.assert_called_once_with(
        "SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),)
    )


@pytest.mark.parametrize("question", ["", "   "])
def test_empty_question_returns_no_results_without_external_calls(monkeypatch, question):
    pool = MagicMock()
    embed_query = Mock()
    monkeypatch.setattr(search, "pool", pool)
    monkeypatch.setattr(search, "embed_query", embed_query)

    assert search.search_chunks(UUID(int=100), question) == []

    embed_query.assert_not_called()
    pool.connection.assert_not_called()
