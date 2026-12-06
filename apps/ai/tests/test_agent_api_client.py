import json
import logging
from decimal import Decimal
from uuid import UUID

import httpx
import pytest

from app.agent import api_client
from app.agent.api_client import (
    ApiAuthError,
    ApiConflict,
    ApiResponseError,
    ApiUnavailable,
    DraftCreated,
    DraftRejected,
    create_draft,
)
from app.agent.proposal import ProposedLine, SupplierDraft

TENANT = UUID("00000000-0000-0000-0000-00000000000a")
RESTAURANT = UUID("00000000-0000-0000-0000-00000000000c")
SUPPLIER = UUID("00000000-0000-0000-0000-0000000000a2")
PRODUCT = UUID("00000000-0000-0000-0000-000000000001")
ORDER = UUID("11111111-1111-1111-1111-111111111111")
THREAD = "8f14e45f-ceea-467a-9575-6a1b2c3d4e5f"
DRAFT = SupplierDraft(SUPPLIER, (ProposedLine(PRODUCT, Decimal("1E+1")),))


@pytest.fixture
def signed_tokens(monkeypatch):
    issued: list[tuple[UUID, str]] = []

    def fake_sign(tenant_id: UUID, thread_id: str) -> str:
        issued.append((tenant_id, thread_id))
        return f"token-{len(issued)}"

    monkeypatch.setattr(api_client, "sign_service_token", fake_sign)
    return issued


class Recorder:
    """Replays the given responses (or exceptions) in order and records every request."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def call(recorder: Recorder, *, max_attempts: int = 3, sleeps: list[float] | None = None):
    client = httpx.Client(base_url="http://api.test", transport=httpx.MockTransport(recorder))
    return create_draft(
        client,
        tenant_id=TENANT,
        thread_id=THREAD,
        restaurant_id=RESTAURANT,
        currency="EUR",
        draft=DRAFT,
        max_attempts=max_attempts,
        sleep=(sleeps.append if sleeps is not None else lambda _: None),
    )


def created(status: int = 201, body=None) -> httpx.Response:
    return httpx.Response(status, json={"id": str(ORDER), "status": "pending_approval"} if body is None else body)


def test_sends_contract_body_with_service_token_and_json_accept(signed_tokens):
    recorder = Recorder(created())

    call(recorder)

    request = recorder.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/api/agent/purchase-orders"
    assert request.headers["Authorization"] == "Bearer token-1"
    assert request.headers["Accept"] == "application/json"
    assert json.loads(request.content) == {
        "restaurant_id": str(RESTAURANT),
        "supplier_id": str(SUPPLIER),
        "currency": "EUR",
        "lines": [{"product_id": str(PRODUCT), "quantity": "10"}],
    }
    assert signed_tokens == [(TENANT, THREAD)]


def test_body_carries_no_tenant_or_thread(signed_tokens):
    recorder = Recorder(created())

    call(recorder)

    body = json.loads(recorder.requests[0].content)
    assert "tenant_id" not in body and "thread_id" not in body


@pytest.mark.parametrize(("status", "is_new"), [(201, True), (200, False)])
def test_success_returns_created_outcome(signed_tokens, status, is_new):
    assert call(Recorder(created(status))) == DraftCreated(SUPPLIER, ORDER, created=is_new)


def test_timeout_then_existing_draft_recovers_order_id_with_fresh_token(signed_tokens):
    sleeps: list[float] = []
    recorder = Recorder(httpx.ReadTimeout("read timed out"), created(200))

    outcome = call(recorder, sleeps=sleeps)

    assert outcome == DraftCreated(SUPPLIER, ORDER, created=False)
    assert [r.headers["Authorization"] for r in recorder.requests] == ["Bearer token-1", "Bearer token-2"]
    assert sleeps == [0.5]


def test_server_errors_are_retried_with_backoff(signed_tokens):
    sleeps: list[float] = []
    recorder = Recorder(httpx.Response(503), httpx.Response(500), created())

    assert call(recorder, sleeps=sleeps).created is True
    assert sleeps == [0.5, 1.0]


def test_exhausted_attempts_raise_unavailable_with_cause_and_no_final_sleep(signed_tokens):
    sleeps: list[float] = []
    recorder = Recorder(httpx.ConnectError("refused"), httpx.Response(502), httpx.ConnectError("refused"))

    with pytest.raises(ApiUnavailable) as excinfo:
        call(recorder, sleeps=sleeps)

    assert isinstance(excinfo.value.__cause__, httpx.ConnectError)
    assert len(recorder.requests) == 3
    assert sleeps == [0.5, 1.0]


def test_validation_rejection_is_an_outcome_not_an_exception(signed_tokens, caplog):
    detail = {"message": "Missing supplier prices.", "missing_product_ids": [str(PRODUCT)]}
    recorder = Recorder(httpx.Response(422, json=detail))

    with caplog.at_level(logging.WARNING, logger="app.agent.api_client"):
        outcome = call(recorder)

    assert outcome == DraftRejected(SUPPLIER, 422, detail)
    assert len(recorder.requests) == 1
    assert str(SUPPLIER) in caplog.text


def test_rejection_with_non_json_body_keeps_the_text(signed_tokens):
    outcome = call(Recorder(httpx.Response(422, text="Unprocessable")))

    assert outcome == DraftRejected(SUPPLIER, 422, "Unprocessable")


@pytest.mark.parametrize(
    ("status", "error"),
    [(409, ApiConflict), (401, ApiAuthError), (403, ApiResponseError), (404, ApiResponseError), (302, ApiResponseError)],
)
def test_client_errors_are_not_retried(signed_tokens, status, error):
    recorder = Recorder(httpx.Response(status, text="no"))

    with pytest.raises(error):
        call(recorder)

    assert len(recorder.requests) == 1


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(201, text="not json"),
        httpx.Response(201, json=["not", "an", "object"]),
        httpx.Response(201, json={"status": "pending_approval"}),
        httpx.Response(200, json={"id": "not-a-uuid"}),
        httpx.Response(200, json={"id": 42}),
    ],
)
def test_malformed_success_response_is_an_error(signed_tokens, response):
    with pytest.raises(ApiResponseError):
        call(Recorder(response))


def test_max_attempts_below_one_is_rejected_before_any_request(signed_tokens):
    recorder = Recorder()

    with pytest.raises(ValueError):
        call(recorder, max_attempts=0)

    assert recorder.requests == []
