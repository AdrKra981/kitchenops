from app import ollama
import json
import re
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.config import CONTEXT_MARGIN_TOKENS, Settings
from app.invoices import llm
from app.invoices.schema import InvoiceExtraction



@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    """The gateway retries transient failures; tests must not wait for real backoff."""
    from app import llm_gateway

    monkeypatch.setattr(llm_gateway, "backoff_delay", lambda *args: 0)

@pytest.fixture(autouse=True)
def settings(monkeypatch):
    settings = SimpleNamespace(
        ollama_base_url="http://localhost:11434",
        ollama_chat_model="qwen3.5:9b",
        ollama_num_ctx=8192,
    )
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def response_data():
    invoice = {
        "supplier_name": "Example Supplier",
        "supplier_vat_number": None,
        "invoice_number": "INV-001",
        "issue_date": "2026-11-07",
        "due_date": None,
        "currency": "EUR",
        "net_total": "22.00",
        "vat_total": "0.00",
        "gross_total": "22.00",
        "lines": [
            {
                "description": "Salmon",
                "quantity": "1",
                "unit": "kg",
                "unit_price": "22.00",
                "line_total": "22.00",
                "vat_rate": None,
            }
        ],
    }
    return {
        "done_reason": "stop",
        "message": {"content": json.dumps(invoice)},
        "prompt_eval_count": 128,
        "eval_count": 64,
        "total_duration": 2_500_000_000,
    }


@pytest.fixture(autouse=True)
def fake_http(monkeypatch, response_data):
    requests = []

    def post(url, **kwargs):
        requests.append(kwargs)
        return httpx.Response(
            200,
            json=response_data,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr("app.ollama.httpx.post", post)
    return requests


def test_valid_response_returns_extraction_result(response_data):
    result = llm.extract_invoice("Salmon 22.00")

    assert isinstance(result, llm.ExtractionResult)
    assert result.invoice == InvoiceExtraction.model_validate(
        json.loads(response_data["message"]["content"])
    )
    assert result.duration_s == 2.5
    assert result.prompt_tokens == 128
    assert result.eval_count == 64


def test_invalid_content_json_raises_extraction_error(response_data):
    response_data["message"]["content"] = "{invalid JSON"

    with pytest.raises(llm.ExtractionError):
        llm.extract_invoice("Salmon 22.00")


def test_missing_required_invoice_number_raises_extraction_error(response_data):
    invoice = json.loads(response_data["message"]["content"])
    del invoice["invoice_number"]
    response_data["message"]["content"] = json.dumps(invoice)

    with pytest.raises(llm.ExtractionError, match="invoice_number"):
        llm.extract_invoice("Salmon 22.00")


def test_truncated_response_raises_extraction_error(response_data):
    response_data["done_reason"] = "length"

    with pytest.raises(llm.ExtractionError):
        llm.extract_invoice("Salmon 22.00")


@pytest.mark.parametrize("eval_count", [True, -1, 1.5, "64", None])
def test_invalid_generated_token_count_is_rejected(response_data, eval_count):
    response_data["eval_count"] = eval_count

    with pytest.raises(llm.ExtractionError, match="invalid generated token count"):
        llm.extract_invoice("Salmon 22.00")


def test_zero_generated_token_count_is_preserved(response_data):
    response_data["eval_count"] = 0

    assert llm.extract_invoice("Salmon 22.00").eval_count == 0


def test_missing_generated_token_count_is_rejected(response_data):
    del response_data["eval_count"]

    with pytest.raises(llm.ExtractionError, match="missing message content or usage metadata"):
        llm.extract_invoice("Salmon 22.00")


def test_prompt_at_context_limit_raises_extraction_error(response_data, settings):
    response_data["prompt_eval_count"] = settings.ollama_num_ctx

    with pytest.raises(llm.ExtractionError):
        llm.extract_invoice("Salmon 22.00")


def test_user_message_uses_fresh_markers_and_wraps_invoice_text():
    text = "Salmon 22.00"
    first = llm._build_user_message(text)
    second = llm._build_user_message(text)
    first_marker = re.search(r"<(invoice-[0-9a-f]{16})>", first)
    second_marker = re.search(r"<(invoice-[0-9a-f]{16})>", second)

    assert first_marker is not None
    assert second_marker is not None
    assert first_marker.group(1) != second_marker.group(1)
    for message, marker in ((first, first_marker), (second, second_marker)):
        tag = marker.group(1)
        assert f"<{tag}>\n{text}\n</{tag}>" in message


@pytest.mark.parametrize("failure_type", [httpx.ReadTimeout, httpx.ConnectError])
def test_transport_failure_is_retryable_not_a_review_error(monkeypatch, failure_type):
    failure = failure_type("UNTRUSTED_DETAILS")

    def post(*args, **kwargs):
        raise failure

    monkeypatch.setattr("app.ollama.httpx.post", post)

    with pytest.raises(llm.ExtractionUnavailable) as error:
        llm.extract_invoice("Salmon 22.00")

    assert isinstance(error.value.__cause__, ollama.OllamaUnavailable)
    assert error.value.__cause__.__cause__ is failure
    assert not isinstance(error.value, llm.ExtractionError)
    assert "UNTRUSTED_DETAILS" not in str(error.value)


@pytest.mark.parametrize("status_code", [500, 503])
def test_server_failure_is_retryable_not_a_review_error(monkeypatch, status_code):
    response = httpx.Response(
        status_code,
        text="UNTRUSTED_DETAILS",
        request=httpx.Request("POST", "http://localhost:11434/api/chat"),
    )
    monkeypatch.setattr("app.ollama.httpx.post", lambda *args, **kwargs: response)

    with pytest.raises(llm.ExtractionUnavailable) as error:
        llm.extract_invoice("Salmon 22.00")

    assert isinstance(error.value.__cause__, ollama.OllamaUnavailable)
    assert isinstance(error.value.__cause__.__cause__, httpx.HTTPStatusError)
    assert not isinstance(error.value, llm.ExtractionError)
    assert "UNTRUSTED_DETAILS" not in str(error.value)


@pytest.mark.parametrize("status_code", [400, 404])
def test_client_http_error_propagates_without_wrapping(monkeypatch, status_code):
    response = httpx.Response(
        status_code,
        text="UNTRUSTED_DETAILS",
        request=httpx.Request("POST", "http://localhost:11434/api/chat"),
    )
    monkeypatch.setattr("app.ollama.httpx.post", lambda *args, **kwargs: response)

    with pytest.raises(httpx.HTTPStatusError) as error:
        llm.extract_invoice("Salmon 22.00")

    assert error.value.response is response
    assert error.value.__cause__ is None


def test_settings_validation_error_propagates_unchanged(monkeypatch):
    def invalid_settings():
        return Settings(
            _env_file=None,
            database_url="postgresql://localhost/kitchenops",
            ollama_num_ctx=CONTEXT_MARGIN_TOKENS,
        )

    monkeypatch.setattr(llm, "get_settings", invalid_settings)

    with pytest.raises(ValidationError) as error:
        llm.extract_invoice("Salmon 22.00")

    assert any(problem["loc"] == ("ollama_num_ctx",) for problem in error.value.errors())


@pytest.mark.parametrize("model", ["", " \t "])
def test_invalid_explicit_model_is_not_wrapped_as_review_error(model):
    with pytest.raises(ValidationError):
        llm.extract_invoice("Salmon 22.00", model=model)


def test_schema_is_shared_between_format_and_prompt(fake_http):
    llm.extract_invoice("Salmon 22.00")
    body = fake_http[0]["json"]

    assert body["format"] is llm.INVOICE_SCHEMA
    assert json.dumps(body["format"]) in body["messages"][1]["content"]


@pytest.mark.parametrize("model", [None, "gemma4:e4b"])
def test_request_uses_reproducible_options_and_selected_model(fake_http, settings, model):
    settings.ollama_num_ctx = 4096
    settings.ollama_chat_model = "configured-model"

    if model is None:
        llm.extract_invoice("Salmon 22.00")
    else:
        llm.extract_invoice("Salmon 22.00", model=model)

    assert len(fake_http) == 1
    body = fake_http[0]["json"]
    assert body["think"] is False
    assert body["stream"] is False
    assert body["options"]["temperature"] == 0
    assert body["options"]["num_ctx"] == settings.ollama_num_ctx
    assert body["options"]["num_predict"] == llm.MAX_GENERATED_TOKENS
    assert body["model"] == (settings.ollama_chat_model if model is None else model)


def test_whitespace_only_text_is_rejected_without_http(fake_http):
    with pytest.raises(llm.ExtractionError, match="empty"):
        llm.extract_invoice("   ")

    assert fake_http == []
