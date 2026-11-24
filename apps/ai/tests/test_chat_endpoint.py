from unittest.mock import Mock

import pytest

from app.chat.answer import ChatAnswer, ChatUnavailable
from app.chat.schemas import ChatRequest
from tests.conftest import TENANT_A, TENANT_B


@pytest.fixture
def answer_question(monkeypatch):
    mock = Mock()
    monkeypatch.setattr("app.main.answer_question", mock)
    return mock


@pytest.fixture
def headers(make_token):
    return {"Authorization": f"Bearer {make_token(TENANT_A)}"}


def test_chat_requires_token(client, answer_question):
    response = client.post("/chat", json={"question": "Where is the guide?"})

    assert response.status_code == 401
    answer_question.assert_not_called()


def test_chat_passes_jwt_tenant_and_request_question(client, headers, answer_question):
    question = "Where is the guide?"
    answer_question.return_value = ChatAnswer(answer="On the shelf.", sources=[], warning=None)

    response = client.post("/chat", headers=headers, json={"question": question})

    assert response.status_code == 200
    assert response.json() == {"answer": "On the shelf.", "sources": [], "warning": None}
    answer_question.assert_called_once_with(TENANT_A, question)


def test_chat_ignores_tenant_id_in_request_body(client, headers, answer_question):
    question = "Where is the guide?"
    answer_question.return_value = ChatAnswer(answer="On the shelf.", sources=[], warning=None)

    response = client.post(
        "/chat", headers=headers, json={"question": question, "tenant_id": str(TENANT_B)}
    )

    assert response.status_code == 200
    answer_question.assert_called_once_with(TENANT_A, question)
    assert "tenant_id" not in ChatRequest.model_fields


@pytest.mark.parametrize("question", ["   ", "a" * 2001], ids=["whitespace", "too-long"])
def test_chat_rejects_invalid_question(client, headers, answer_question, question):
    response = client.post("/chat", headers=headers, json={"question": question})

    assert response.status_code == 422
    answer_question.assert_not_called()


def test_chat_unavailable_returns_503_without_error_details(client, headers, answer_question):
    private_detail = "private upstream diagnostic"
    answer_question.side_effect = ChatUnavailable(private_detail)

    response = client.post("/chat", headers=headers, json={"question": "Where is the guide?"})

    assert response.status_code == 503
    assert private_detail not in response.text
