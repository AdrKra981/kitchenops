import pytest

from app.ingest.chunking import chunk_text


@pytest.mark.parametrize("text", ["", "   ", "\n\n\t", "\r\n\r\n"])
def test_empty_text_returns_no_chunks(text: str):
    assert chunk_text(text) == []


def test_short_text_returns_one_chunk():
    assert chunk_text("  Short document text.  ") == ["Short document text."]


@pytest.mark.parametrize("max_chars", [1, 2, 8, 32, 1500])
def test_chunks_do_not_exceed_max_chars(max_chars: int):
    text = "First paragraph.\n\n" + "Long paragraph. " * 240 + "\n\nLast paragraph."

    chunks = chunk_text(text, max_chars=max_chars)

    assert chunks
    assert all(0 < len(chunk) <= max_chars for chunk in chunks)


@pytest.mark.parametrize("separator", ["\n\n", "\r\n\r\n", "\r\r"])
@pytest.mark.parametrize("max_chars", [32, 64])
def test_every_paragraph_is_preserved(separator: str, max_chars: int):
    paragraphs = [
        "The first document paragraph.",
        "The second lists requirements.",
        "The third contains exceptions.",
        "The fourth ends the document.",
    ]
    text = separator.join(f"  {paragraph}  " for paragraph in paragraphs)

    chunks = chunk_text(text, max_chars=max_chars)

    assert len(chunks) > 1
    for paragraph in paragraphs:
        assert any(paragraph in chunk for chunk in chunks), paragraph


@pytest.mark.parametrize("max_chars", [5, 32, 1500])
def test_chunking_is_deterministic(max_chars: int):
    text = "First paragraph.\r\n\r\nSecond paragraph.\n\n" + "Long paragraph. " * 200

    assert chunk_text(text, max_chars=max_chars) == chunk_text(text, max_chars=max_chars)


def test_last_paragraph_overlaps_when_it_fits():
    assert chunk_text("aaa\n\nbbb\n\nccc", max_chars=8) == [
        "aaa\n\nbbb",
        "bbb\n\nccc",
    ]


def test_long_paragraph_is_preserved_across_chunks():
    paragraph = ("A long paragraph with words. " * 20).strip()

    chunks = chunk_text(paragraph, max_chars=32)

    assert len(chunks) > 1
    assert "".join(chunks) == paragraph
