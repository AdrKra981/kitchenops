import json
import os
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.ollama import OllamaResponse, OllamaResponseError, OllamaUnavailable

QUESTION = "Which cereals containing gluten must be declared?"
CHUNKS = [
    {"title": "EU 1169/2011", "content": "Cereals containing gluten: wheat, rye, barley, oats.", "source_url": "https://eur-lex.example/1169", "scope": "eu"},
    {"title": "House rules", "content": "Label every container.", "source_url": None, "scope": "tenant"},
]


@pytest.fixture
def answer(monkeypatch):
    if "DATABASE_URL" not in os.environ and not (BASE_DIR / ".env").exists():
        monkeypatch.setenv("DATABASE_URL", "postgresql://unused.invalid/test")
    from app.chat import answer

    monkeypatch.setattr(answer, "get_settings", lambda: SimpleNamespace(
        ollama_base_url="http://ollama.invalid", ollama_chat_model="test-model", ollama_num_ctx=8192))
    return answer


class FakeStream:
    """Replaces ollama.chat_stream with a real generator (closing() needs .close()) and records what happened."""

    def __init__(self, *items, fail_with: Exception | None = None):
        self.items = items
        self.fail_with = fail_with
        self.calls = 0
        self.closed = False

    def __call__(self, messages, **kwargs):
        self.calls += 1
        self.messages = messages

        def generate():
            try:
                yield from self.items
                if self.fail_with is not None:
                    raise self.fail_with
            finally:
                self.closed = True

        return generate()


def final(content: str) -> OllamaResponse:
    return OllamaResponse(content=content, prompt_tokens=100, eval_count=5, duration_s=1.0)


def test_tokens_then_done_with_cited_sources(answer, monkeypatch):
    fake = FakeStream("Wheat", ", rye [1].", final("Wheat, rye [1]."))
    monkeypatch.setattr(answer.ollama, "chat_stream", fake)

    events = list(answer.stream_answer(QUESTION, CHUNKS))

    assert events[:2] == [{"event": "token", "data": {"text": "Wheat"}}, {"event": "token", "data": {"text": ", rye [1]."}}]
    assert events[2] == {"event": "done", "data": {
        "answer": "Wheat, rye [1].",
        "sources": [{"number": 1, "title": "EU 1169/2011", "source_url": "https://eur-lex.example/1169", "scope": "eu"}],
        "warning": None,
    }}
    assert fake.closed


def test_answer_without_valid_citations_carries_the_warning(answer, monkeypatch):
    monkeypatch.setattr(answer.ollama, "chat_stream", FakeStream("No idea [7].", final("No idea [7].")))

    done = list(answer.stream_answer(QUESTION, CHUNKS))[-1]

    assert done["data"]["sources"] == []
    assert done["data"]["warning"] == answer.CITATION_WARNING


def test_no_chunks_means_no_model_call(answer, monkeypatch):
    fake = FakeStream()
    monkeypatch.setattr(answer.ollama, "chat_stream", fake)

    events = list(answer.stream_answer(QUESTION, []))

    assert events == [{"event": "done", "data": {"answer": answer.NO_DOCUMENTS_ANSWER, "sources": [], "warning": None}}]
    assert fake.calls == 0


@pytest.mark.parametrize("failure", [OllamaUnavailable("down"), OllamaResponseError("cut by length")])
def test_failure_after_tokens_ends_with_a_generic_error_event(answer, monkeypatch, failure):
    fake = FakeStream("Wheat, ", fail_with=failure)
    monkeypatch.setattr(answer.ollama, "chat_stream", fake)

    events = list(answer.stream_answer(QUESTION, CHUNKS))

    assert events[0] == {"event": "token", "data": {"text": "Wheat, "}}
    assert events[-1]["event"] == "error"
    assert str(failure) not in json.dumps(events[-1])
    assert not any(e["event"] == "done" for e in events)
    assert fake.closed


def test_consumer_stopping_early_closes_the_model_stream(answer, monkeypatch):
    fake = FakeStream("A", "B", "C", final("ABC"))
    monkeypatch.setattr(answer.ollama, "chat_stream", fake)

    events = answer.stream_answer(QUESTION, CHUNKS)
    next(events)
    events.close()  # what the server does when the browser tab is closed

    assert fake.closed


# Endpoint: SSE framing, auth, and retrieval before the stream starts.

def parse_sse(body: str) -> list[tuple[str, dict]]:
    parsed = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        parsed.append((fields["event"], json.loads(fields["data"])))
    return parsed


@pytest.fixture
def http(monkeypatch, rsa_keys, answer):
    from app import main

    monkeypatch.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
    monkeypatch.setattr(main, "search_chunks", lambda tenant_id, question: CHUNKS)
    return TestClient(main.app)


def test_endpoint_streams_server_sent_events(http, answer, monkeypatch, make_token):
    from tests.conftest import TENANT_A

    monkeypatch.setattr(answer.ollama, "chat_stream", FakeStream("Line one\nline two [1].", final("Line one\nline two [1].")))

    response = http.post("/chat/stream", json={"question": QUESTION}, headers={"Authorization": f"Bearer {make_token(TENANT_A)}"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["token", "done"]
    assert events[0][1] == {"text": "Line one\nline two [1]."}  # a newline in model text must not split the event


def test_endpoint_keeps_polish_characters_readable(http, answer, monkeypatch, make_token):
    from tests.conftest import TENANT_A

    monkeypatch.setattr(answer.ollama, "chat_stream", FakeStream("Żyto [1].", final("Żyto [1].")))

    response = http.post("/chat/stream", json={"question": QUESTION}, headers={"Authorization": f"Bearer {make_token(TENANT_A)}"})

    assert "Żyto" in response.text


def test_endpoint_requires_documents_scope(http, make_token):
    from tests.conftest import TENANT_A

    token = make_token(TENANT_A, scope="stock:read")

    assert http.post("/chat/stream", json={"question": QUESTION}, headers={"Authorization": f"Bearer {token}"}).status_code == 403


def test_endpoint_validates_the_question_before_streaming(http, make_token):
    from tests.conftest import TENANT_A

    response = http.post("/chat/stream", json={"question": ""}, headers={"Authorization": f"Bearer {make_token(TENANT_A)}"})

    assert response.status_code == 422


# Disconnect handling. Three traps found live: Starlette never closes a sync body iterator; close() does not
# travel through a plain for loop; an await in finally is cancelled immediately unless shielded.

class StillConnected:
    async def is_disconnected(self) -> bool:
        return False


class DisconnectsAfter:
    def __init__(self, chunks_before: int):
        self.remaining = chunks_before

    async def is_disconnected(self) -> bool:
        self.remaining -= 1
        return self.remaining < 0


def full_chain(answer, main, request):
    return main._close_on_disconnect(main._sse(answer.stream_answer(QUESTION, CHUNKS)), request)


@pytest.mark.anyio
async def test_wrapper_passes_every_chunk_through_and_finishes(answer):
    from app import main

    received = [chunk async for chunk in main._close_on_disconnect((c for c in ["a", "b", "c"]), StillConnected())]

    assert received == ["a", "b", "c"]


@pytest.mark.anyio
async def test_disconnect_closes_the_whole_chain_down_to_the_model_stream(answer, monkeypatch):
    from app import main

    fake = FakeStream("A", "B", "C", final("ABC"))
    monkeypatch.setattr(answer.ollama, "chat_stream", fake)

    received = [chunk async for chunk in full_chain(answer, main, DisconnectsAfter(1))]

    assert len(received) == 1
    assert fake.closed, "close() must reach chat_stream through _sse and stream_answer"


@pytest.mark.anyio
async def test_cancellation_by_the_server_still_closes_the_model_stream(answer, monkeypatch):
    import anyio

    from app import main

    fake = FakeStream("A", "B", "C", final("ABC"))
    monkeypatch.setattr(answer.ollama, "chat_stream", fake)

    with anyio.CancelScope() as scope:

        class CancelledByServer:
            calls = 0

            async def is_disconnected(self) -> bool:
                self.calls += 1
                if self.calls > 1:
                    scope.cancel()  # what Starlette's disconnect listener does to the streaming task
                    await anyio.sleep(0)
                return False

        async for _ in full_chain(answer, main, CancelledByServer()):
            pass

    assert fake.closed, "the cleanup await in finally must be shielded from cancellation"
