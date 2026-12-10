import json

import httpx
import pytest

from app import ollama
from app.ollama import OllamaResponse, OllamaResponseError, OllamaUnavailable, chat_stream

BASE_URL = "http://ollama.test"
MESSAGES = [{"role": "user", "content": "Is gluten an allergen?"}]
NUM_CTX = 8192
RealClient = httpx.Client


def ndjson(*records) -> bytes:
    return b"".join(json.dumps(record).encode() + b"\n" for record in records)


def piece(text: str) -> dict:
    return {"message": {"role": "assistant", "content": text}, "done": False}


def done(prompt_tokens: int = 120, done_reason: str = "stop") -> dict:
    return {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": done_reason,
            "prompt_eval_count": prompt_tokens, "eval_count": 3, "total_duration": 2_500_000_000}


class CutStream(httpx.SyncByteStream):
    """Sends the given bytes, then drops the connection like a crashed server."""

    def __init__(self, data: bytes):
        self.data = data

    def __iter__(self):
        yield self.data
        raise httpx.RemoteProtocolError("peer closed connection without sending complete message body")


@pytest.fixture
def ollama_server(monkeypatch):
    """Routes chat_stream's httpx.Client to a handler; records requests and whether the client was closed."""
    state = {"requests": [], "closed": 0, "handler": None}

    class RecordingClient(RealClient):
        def close(self) -> None:
            state["closed"] += 1
            super().close()

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        return state["handler"](request)

    monkeypatch.setattr(ollama.httpx, "Client", lambda **kwargs: RecordingClient(transport=httpx.MockTransport(handler), **kwargs))
    return state


def run(**kwargs):
    return list(chat_stream(MESSAGES, base_url=BASE_URL, model="qwen3.5:9b", num_ctx=NUM_CTX, **kwargs))


def test_yields_pieces_then_the_validated_full_response(ollama_server):
    ollama_server["handler"] = lambda r: httpx.Response(200, content=ndjson(piece("Gluten"), piece(" is"), piece(" listed."), done()))

    items = run()

    assert items[:3] == ["Gluten", " is", " listed."]
    assert items[3] == OllamaResponse(content="Gluten is listed.", prompt_tokens=120, eval_count=3, duration_s=2.5)
    body = json.loads(ollama_server["requests"][0].content)
    assert body["stream"] is True
    assert str(ollama_server["requests"][0].url) == f"{BASE_URL}/api/chat"


def test_blank_lines_and_empty_pieces_are_skipped(ollama_server):
    content = ndjson(piece("A")) + b"\n\n" + ndjson(piece(""), piece("B"), done())
    ollama_server["handler"] = lambda r: httpx.Response(200, content=content)

    items = run()

    assert items[:-1] == ["A", "B"]
    assert items[-1].content == "AB"


def test_stream_that_ends_without_done_is_untrustworthy_after_pieces_were_sent(ollama_server):
    ollama_server["handler"] = lambda r: httpx.Response(200, content=ndjson(piece("Half an ans")))
    received = []

    with pytest.raises(OllamaResponseError):
        for item in chat_stream(MESSAGES, base_url=BASE_URL, model="m", num_ctx=NUM_CTX):
            received.append(item)

    assert received == ["Half an ans"]


def test_connection_dropped_mid_stream_is_unavailable(ollama_server):
    ollama_server["handler"] = lambda r: httpx.Response(200, stream=CutStream(ndjson(piece("Half"))))
    received = []

    with pytest.raises(OllamaUnavailable):
        for item in chat_stream(MESSAGES, base_url=BASE_URL, model="m", num_ctx=NUM_CTX):
            received.append(item)

    assert received == ["Half"]
    assert ollama_server["closed"] == 1


@pytest.mark.parametrize(
    "final",
    [done(done_reason="length"), done(prompt_tokens=NUM_CTX - 10), {**done(), "eval_count": "3"}],
    ids=["cut-by-length", "near-context-limit", "bad-counter"],
)
def test_final_record_gets_the_same_checks_as_chat(ollama_server, final):
    ollama_server["handler"] = lambda r: httpx.Response(200, content=ndjson(piece("x"), final))

    with pytest.raises(OllamaResponseError):
        run()


@pytest.mark.parametrize(
    "content",
    [b"not json\n", ndjson(["a list"]), ndjson({"error": "model not found"}), ndjson({"message": {"content": 5}, "done": False})],
    ids=["not-json", "not-object", "error-record", "non-string-content"],
)
def test_malformed_stream_lines_are_rejected(ollama_server, content):
    ollama_server["handler"] = lambda r: httpx.Response(200, content=content)

    with pytest.raises(OllamaResponseError):
        run()


def test_server_error_is_unavailable_and_client_error_propagates(ollama_server):
    ollama_server["handler"] = lambda r: httpx.Response(503)
    with pytest.raises(OllamaUnavailable):
        run()

    ollama_server["handler"] = lambda r: httpx.Response(404)
    with pytest.raises(httpx.HTTPStatusError):
        run()


def test_connection_refused_is_unavailable(ollama_server):
    def refuse(request):
        raise httpx.ConnectError("refused")

    ollama_server["handler"] = refuse

    with pytest.raises(OllamaUnavailable):
        run()


def test_closing_the_generator_early_closes_the_connection(ollama_server):
    ollama_server["handler"] = lambda r: httpx.Response(200, content=ndjson(piece("A"), piece("B"), piece("C"), done()))
    pieces = chat_stream(MESSAGES, base_url=BASE_URL, model="m", num_ctx=NUM_CTX)

    assert next(pieces) == "A"
    assert ollama_server["closed"] == 0
    pieces.close()  # what contextlib.closing does when the consumer stops early

    assert ollama_server["closed"] == 1


def test_plain_chat_still_asks_for_a_single_response():
    body = ollama.build_chat_request(MESSAGES, model="m", num_ctx=NUM_CTX)

    assert body["stream"] is False
