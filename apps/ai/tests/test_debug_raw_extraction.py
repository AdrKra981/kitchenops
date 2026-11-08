import json
from types import SimpleNamespace

import httpx
import pytest

from app.invoices import llm
from scripts import debug_raw_extraction as debug


@pytest.mark.parametrize("model", [None, "gemma4:e4b"])
def test_request_matches_extraction_and_prints_untrusted_response(monkeypatch, capsys, model):
    settings = SimpleNamespace(
        ollama_base_url="http://localhost:11434/", ollama_chat_model="qwen3.5:9b", ollama_num_ctx=4096,
    )
    monkeypatch.setattr(debug, "get_settings", lambda: settings)
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    monkeypatch.setattr(llm.secrets, "token_hex", lambda size: "0123456789abcdef")
    text = "Invoice INV-002\nSalmon 22.00"
    monkeypatch.setattr(debug, "extract_visible_text", lambda path: (text, []))
    content = 'Not valid invoice JSON\n{"unfinished":'
    thinking = "Diagnostic thinking\nSecond line"
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "message": {"content": content, "thinking": thinking},
            "done_reason": "length", "eval_count": 40, "eval_duration": 2_000_000_000,
        })
    monkeypatch.setattr(debug.httpx, "post", post)

    with pytest.raises(llm.ExtractionError):
        llm.extract_invoice(text, model=model)
    args = [] if model is None else ["--model", model]
    assert debug.main(args) == 0

    assert len(calls) == 2
    assert calls[0] == calls[1]
    assert calls[1][1]["json"]["format"] is llm.INVOICE_SCHEMA
    output = capsys.readouterr().out
    assert content in output
    assert thinking in output
    assert "done_reason: length" in output
    assert "eval_count: 40" in output
    assert "eval_duration (ns): 2000000000" in output
    assert "20.00 tokens/s" in output


@pytest.mark.parametrize("duration", [None, 0])
def test_missing_or_zero_duration_has_no_speed(monkeypatch, capsys, duration):
    monkeypatch.setattr(debug, "get_settings", lambda: SimpleNamespace(
        ollama_base_url="http://localhost:11434", ollama_chat_model="test-model", ollama_num_ctx=8192,
    ))
    monkeypatch.setattr(debug, "extract_visible_text", lambda path: ("Invoice", []))
    monkeypatch.setattr(debug.httpx, "post", lambda url, **kwargs: httpx.Response(
        200, request=httpx.Request("POST", url), json={
            "message": {"content": "raw response"}, "done_reason": "stop",
            "eval_count": 40, "eval_duration": duration,
        },
    ))

    assert debug.main([]) == 0

    output = capsys.readouterr().out
    assert "Generation speed: n/a" in output
    assert "message.thinking:" not in output


def test_repeat_reports_every_attempt_and_only_prints_failed_content(monkeypatch, capsys):
    monkeypatch.setattr(debug, "get_settings", lambda: SimpleNamespace(
        ollama_base_url="http://localhost:11434", ollama_chat_model="test-model", ollama_num_ctx=8192,
    ))
    texts = []
    def extract_text(path):
        texts.append(path)
        return "Invoice", []
    monkeypatch.setattr(debug, "extract_visible_text", extract_text)
    valid = json.dumps({
        "supplier_name": "Supplier", "supplier_vat_number": None,
        "invoice_number": "SUCCESS-ONLY", "issue_date": None, "due_date": None,
        "currency": "EUR", "net_total": "22", "vat_total": "0", "gross_total": "22",
        "lines": [{"description": "Salmon", "quantity": "1", "unit": "kg",
                   "unit_price": "22", "line_total": "22", "vat_rate": None}],
    })
    contents = [valid, "FAILED: not JSON", valid]
    requests = []
    def post(url, **kwargs):
        content = contents[len(requests)]
        requests.append(kwargs)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "message": {"content": content, "thinking": "failed thoughts" if content != valid else "hidden thoughts"},
            "done_reason": "stop", "eval_count": 100, "eval_duration": 1_000_000_000,
        })
    monkeypatch.setattr(debug.httpx, "post", post)

    assert debug.main(["--repeat", "3"]) == 0

    output = capsys.readouterr().out
    assert len(requests) == 3
    assert len(texts) == 1
    assert all("Invoice" in request["json"]["messages"][1]["content"] for request in requests)
    for number in range(1, 4):
        assert f"Attempt {number}/3" in output
    assert output.count("schema_valid: True") == 2
    assert output.count("schema_valid: False") == 1
    assert output.count("eval_count: 100") == 3
    assert output.count("content_length:") == 3
    assert "FAILED: not JSON" in output
    assert "failed thoughts" in output
    assert "hidden thoughts" not in output
    assert "SUCCESS-ONLY" not in output
    assert "Schema validation passed: 2/3" in output


@pytest.mark.parametrize("repeat", ["0", "-1"])
def test_repeat_must_be_positive(repeat):
    with pytest.raises(SystemExit) as exc:
        debug.main(["--repeat", repeat])
    assert exc.value.code == 2
