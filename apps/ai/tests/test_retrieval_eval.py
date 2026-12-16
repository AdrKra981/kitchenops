"""Retrieval eval helpers (ADR-016) and the golden set itself; no database or Ollama needed."""
import json
import re
from pathlib import Path

import pytest

from app.evals.retrieval import first_hit_rank, is_hit, load_golden, normalize
from app.ingest.chunking import chunk_text

DOCUMENTS = Path(__file__).resolve().parents[3] / "data" / "documents"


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
