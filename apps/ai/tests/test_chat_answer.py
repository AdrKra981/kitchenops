import os
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest

from app.config import BASE_DIR


TENANT_ID = UUID(int=1)
QUESTION = "How should I store the ingredients?"



@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    """The gateway retries transient failures; tests must not wait for real backoff."""
    from app import llm_gateway

    monkeypatch.setattr(llm_gateway, "backoff_delay", lambda *args: 0)

@pytest.fixture
def answer(monkeypatch):
    # Importing retrieval initializes a closed pool and requires a database URL.
    if "DATABASE_URL" not in os.environ and not (BASE_DIR / ".env").exists():
        monkeypatch.setenv("DATABASE_URL", "postgresql://unused.invalid/test")
    from app.chat import answer

    settings = SimpleNamespace(
        ollama_base_url="http://ollama.invalid",
        ollama_chat_model="test-model",
        ollama_num_ctx=8192,
    )
    monkeypatch.setattr(answer, "get_settings", lambda: settings)
    return answer


@pytest.fixture
def search(monkeypatch, answer):
    search = Mock(return_value=[
        {"title": "Storage", "content": "Use labels.", "source_url": "https://example.org/storage", "scope": "eu"},
        {"title": "Cleaning", "content": "Wash shelves.", "source_url": None, "scope": "tenant"},
    ])
    monkeypatch.setattr(answer, "search_chunks", search)
    return search


@pytest.fixture
def chat(monkeypatch, answer):
    chat = Mock()
    monkeypatch.setattr(answer.ollama, "chat", chat)
    return chat


def test_no_chunks_returns_fixed_answer_without_model(answer, search, chat):
    search.return_value = []

    result = answer.answer_question(TENANT_ID, QUESTION)

    search.assert_called_once_with(TENANT_ID, QUESTION)
    chat.assert_not_called()
    assert result == answer.ChatAnswer(answer.NO_DOCUMENTS_ANSWER, [], None)


@pytest.mark.parametrize(
    ("content", "number", "title", "source_url", "scope"),
    [
        ("Use labels [1].", 1, "Storage", "https://example.org/storage", "eu"),
        ("Wash shelves [2].", 2, "Cleaning", None, "tenant"),
    ],
)
def test_valid_citation_returns_only_the_cited_source(answer, search, chat, content, number, title, source_url, scope):
    chat.return_value = SimpleNamespace(content=content)

    result = answer.answer_question(TENANT_ID, QUESTION)

    assert result.answer == content
    assert result.warning is None
    assert result.sources == [
        answer.ChatSource(number=number, title=title, source_url=source_url, scope=scope)
    ]


@pytest.mark.parametrize("content", ["Use labels [7].", "Use labels."])
def test_invalid_or_missing_citation_warns_and_returns_no_sources(answer, search, chat, content):
    chat.return_value = SimpleNamespace(content=content)

    result = answer.answer_question(TENANT_ID, QUESTION)

    assert result == answer.ChatAnswer(content, [], answer.CITATION_WARNING)


def test_ollama_unavailable_raises_chat_unavailable(answer, search, chat):
    failure = answer.ollama.OllamaUnavailable("Ollama is unavailable")
    chat.side_effect = failure

    with pytest.raises(answer.ChatUnavailable) as error:
        answer.answer_question(TENANT_ID, QUESTION)

    assert error.value.__cause__ is failure


def test_ollama_response_error_raises_chat_error(answer, search, chat):
    failure = answer.ollama.OllamaResponseError("Ollama response is incomplete")
    chat.side_effect = failure

    with pytest.raises(answer.ChatError) as error:
        answer.answer_question(TENANT_ID, QUESTION)

    assert error.value.__cause__ is failure
