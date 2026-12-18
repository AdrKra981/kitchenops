"""Retrieval eval helpers (ADR-016) and the golden set itself; no database or Ollama needed."""
import json
import re
from pathlib import Path
from unittest.mock import MagicMock, Mock
from uuid import UUID

import pytest

from app.evals import retrieval
from app.evals.retrieval import first_hit_rank, is_hit, load_golden, normalize
from app.ingest.chunking import chunk_text

DOCUMENTS = Path(__file__).resolve().parents[3] / "data" / "documents"


def test_compare_tracks_only_crossings_of_inclusive_cutoff():
    before = {"a": 5, "b": 6, "c": None, "d": 1, "e": 1, "f": None}
    after = {"f": 6, "e": 5, "d": None, "c": 2, "b": 5, "a": 6}
    assert retrieval.compare_with_baseline(before, after) == (["a", "d"], ["b", "c"])
    assert retrieval.compare_with_baseline(before, after, k=1) == (["d", "e"], [])
    assert retrieval.compare_with_baseline(before, before) == ([], [])


@pytest.mark.parametrize("before,after", [({"old": None}, {}), ({}, {"new": 1})])
def test_compare_rejects_different_question_sets(before, after):
    with pytest.raises(ValueError, match="old|new"):
        retrieval.compare_with_baseline(before, after)


@pytest.mark.parametrize("rank", [True, 0, -1, 1.5])
def test_compare_rejects_invalid_ranks(rank):
    with pytest.raises(ValueError, match="Invalid rank"):
        retrieval.compare_with_baseline({"q": 1}, {"q": rank})


@pytest.mark.parametrize("second_rank,exit_code", [(5, 0), (6, 1)])
def test_chat_gate_reports_changes_and_exit_code(second_rank, exit_code, monkeypatch, tmp_path, capsys):
    first, second = load_golden()[:2]
    path = tmp_path / "baseline.json"
    baseline = {"mode": "chat", "ranks": {first.id: 5, second.id: None}}
    path.write_text(json.dumps(baseline), encoding="utf-8")
    monkeypatch.setattr(retrieval, "BASELINE_PATH", path)
    monkeypatch.setattr("app.db.pool", MagicMock())
    monkeypatch.setattr("sys.argv", ["retrieval"])
    monkeypatch.setattr(retrieval, "load_golden", lambda: [first, second])
    monkeypatch.setattr(retrieval, "search_contents", Mock(side_effect=[
        ["unrelated"], ["unrelated"] * (second_rank - 1) + [second.quotes[0]],
    ]))

    assert retrieval.main() == exit_code
    output = capsys.readouterr().out
    assert f"Broken (1): {first.id}" in output
    assert (f"Fixed (1): {second.id}" if second_rank == 5 else "Fixed (0): -") in output
    assert json.loads(path.read_text(encoding="utf-8")) == baseline


def test_write_baseline_saves_selected_mode_and_missing_hits(monkeypatch, tmp_path):
    path = tmp_path / "retrieval_baseline.json"
    monkeypatch.setattr(retrieval, "BASELINE_PATH", path)
    monkeypatch.setattr("app.db.pool", MagicMock())
    questions = load_golden()[:2]
    monkeypatch.setattr(retrieval, "load_golden", lambda: questions)
    monkeypatch.setattr(retrieval, "search_contents", Mock(side_effect=[
        ["unrelated"], ["unrelated", questions[1].quotes[0]],
    ]))
    monkeypatch.setattr("sys.argv", ["retrieval", "--mode", "rrf", "--write-baseline"])

    assert retrieval.main() == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "mode": "rrf",
        "ranks": {questions[0].id: None, questions[1].id: 2},
    }


def test_frozen_uses_question_text_and_restores_both_imports(monkeypatch):
    from app import embeddings
    from app.retrieval import search

    original = embeddings.embed_query, search.embed_query
    saved = json.loads(retrieval.FROZEN_PATH.read_text(encoding="utf-8"))
    monkeypatch.setattr("sys.argv", ["retrieval", "--frozen"])
    monkeypatch.setattr("app.db.pool", MagicMock())

    def check_lookup(questions, mode):
        for question in questions:
            expected = saved["embeddings"][question.id]
            assert search.embed_query(question.question) == expected
            assert embeddings.embed_query(question.question) == expected
        return [retrieval.RetrievalResult(q.id, q.language, 1) for q in questions]

    monkeypatch.setattr(retrieval, "run_retrieval", check_lookup)
    assert retrieval.main() == 0
    assert (embeddings.embed_query, search.embed_query) == original


@pytest.mark.parametrize("problem", ["missing", "model", "dimension"])
def test_frozen_rejects_stale_vectors_before_search(problem, monkeypatch, tmp_path, capsys):
    pool = MagicMock()
    monkeypatch.setattr("app.db.pool", pool)
    monkeypatch.setattr("sys.argv", ["retrieval", "--frozen"])
    saved = json.loads(retrieval.FROZEN_PATH.read_text(encoding="utf-8"))
    question = load_golden()[-1]
    if problem == "missing":
        del saved["embeddings"][question.id]
    elif problem == "model":
        saved["model"] = "wrong-model"
    else:
        saved["embeddings"][question.id].pop()
    path = tmp_path / "question_embeddings.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    monkeypatch.setattr(retrieval, "FROZEN_PATH", path)

    assert retrieval.main() == 1
    pool.open.assert_not_called()
    message = capsys.readouterr().out
    assert "python -m app.evals.question_embeddings" in message
    assert ("wrong-model" if problem == "model" else question.id) in message


def test_rerank_warms_up_once_before_evaluation(monkeypatch):
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    conn.execute.return_value.fetchall.return_value = [{"id": UUID(int=1), "content": "sample"}]
    model = Mock()
    model.predict.return_value = [0.5]
    clock = Mock()
    clock.perf_counter.side_effect = range(6)
    monkeypatch.setattr("sys.argv", ["retrieval", "--mode", "rerank"])
    monkeypatch.setattr("app.db.pool", pool)
    monkeypatch.setattr("app.embeddings.embed_query", Mock(return_value=[0.1]))
    monkeypatch.setattr("app.retrieval.search.vector_search", Mock(return_value=[UUID(int=1)]))
    monkeypatch.setattr("app.retrieval.search.text_search", Mock(return_value=[]))
    monkeypatch.setattr("app.retrieval.rerank.get_model", lambda: model)
    monkeypatch.setattr(retrieval, "RERANK_SECONDS", [])
    monkeypatch.setattr(retrieval, "time", clock)
    monkeypatch.setattr(retrieval, "load_golden", Mock(return_value=load_golden()[:2]))
    events = Mock()
    events.attach_mock(model.predict, "predict")
    events.attach_mock(clock.perf_counter, "timer")

    assert retrieval.main() == 0
    assert events.mock_calls[0].args == ([("warm up", "warm up")],)
    assert model.predict.call_count == 3
    assert retrieval.RERANK_SECONDS == [1, 1]


def test_default_mode_uses_chat_search(monkeypatch):
    question = load_golden()[0]
    search = Mock(return_value=[{"content": question.quotes[0]}])
    monkeypatch.setattr("app.retrieval.search.search_chunks", search)

    assert retrieval.run_retrieval([question])[0].rank == 1
    search.assert_called_once_with(retrieval.TENANT_A, question.question, limit=20)


def test_rrf_fuses_before_limiting_and_restores_order(monkeypatch):
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    ids = [UUID(int=i) for i in range(21)]
    vector = Mock(return_value=ids[:20])
    text = Mock(return_value=[ids[20], ids[1]])
    monkeypatch.setattr("app.db.pool", pool)
    monkeypatch.setattr("app.embeddings.embed_query", lambda question: [0.1])
    monkeypatch.setattr("app.retrieval.search.vector_search", vector)
    monkeypatch.setattr("app.retrieval.search.text_search", text)
    conn.execute.return_value.fetchall.return_value = [
        {"id": key, "content": str(key.int)} for key in reversed(ids)
    ]

    contents = retrieval.search_contents("question", "rrf")

    vector.assert_called_once_with(conn, [0.1], limit=20)
    text.assert_called_once_with(conn, "question", limit=20)
    assert contents == ["1", "0", "20"] + [str(i) for i in range(2, 19)]


def test_normalize_folds_case_typographic_quotes_and_whitespace():
    assert normalize("The ‘Use  By’\n\ndate “here”") == "the 'use by' date \"here\""


@pytest.mark.parametrize("content", [
    "… the date of minimum durability shall be replaced by the ‘use by’ date …",
    "THE DATE OF MINIMUM DURABILITY SHALL BE\nreplaced by the 'use by' date",
])
def test_quote_matches_despite_case_quotes_and_line_breaks(content):
    assert is_hit(content, ("the date of minimum durability shall be replaced by the 'use by' date",))


def test_any_of_several_quotes_is_a_hit():
    assert is_hit("traceability systems", ("hygiene", "traceability"))


def test_missing_quote_is_not_a_hit():
    assert not is_hit("food hygiene", ("traceability",))


def test_rank_counts_from_one():
    assert first_hit_rank(["hit"], ("hit",)) == 1


def test_rank_is_the_first_matching_chunk():
    assert first_hit_rank(["a", "hit one", "hit two"], ("hit",)) == 2


@pytest.mark.parametrize("position, expected_at_5", [(5, True), (6, False)])
def test_hit_on_the_boundary_of_top_5(position, expected_at_5):
    chunks = ["other"] * 20
    chunks[position - 1] = "the quote"
    rank = first_hit_rank(chunks, ("the quote",))

    assert rank == position
    assert (rank <= 5) is expected_at_5


def test_no_hit_returns_none():
    assert first_hit_rank(["a", "b"], ("c",)) is None


@pytest.mark.parametrize("quotes", [[], [""], ["   "], "not a list", [1]])
def test_golden_set_rejects_empty_or_invalid_quotes(tmp_path, quotes):
    path = tmp_path / "golden.json"
    path.write_text(json.dumps([{"id": "q", "question": "?", "language": "en", "source": "x", "quotes": quotes}]))

    with pytest.raises(ValueError):
        load_golden(path)


def test_golden_ids_are_unique():
    ids = [question.id for question in load_golden()]
    assert len(ids) == len(set(ids))


def _paragraphs() -> list[tuple[str, str]]:
    found = []
    for path in sorted(DOCUMENTS.glob("*.txt")):
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
        found += [(path.name, normalize(paragraph)) for paragraph in re.split(r"\n\s*\n", text) if paragraph.strip()]
    return found


@pytest.mark.parametrize("question", load_golden(), ids=lambda question: question.id)
def test_each_quote_appears_in_exactly_one_paragraph_of_the_corpus(question):
    paragraphs = _paragraphs()
    assert paragraphs, f"No documents in {DOCUMENTS}"
    for quote in question.quotes:
        matches = [name for name, paragraph in paragraphs if normalize(quote) in paragraph]
        assert len(matches) == 1, f"{question.id}: {quote!r} found in {len(matches)} paragraphs ({matches})"


@pytest.mark.parametrize("question", load_golden(), ids=lambda question: question.id)
def test_each_quote_survives_chunking(question):
    chunks = [normalize(chunk) for path in sorted(DOCUMENTS.glob("*.txt"))
              for chunk in chunk_text(path.read_text(encoding="utf-8"))]
    for quote in question.quotes:
        assert any(normalize(quote) in chunk for chunk in chunks), f"{question.id}: {quote!r} is split between chunks"
