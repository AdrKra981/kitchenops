import uuid

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth import Principal, require_scope
from app.main import app
from tests.conftest import DROP

TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
ALL = ["stock:read", "documents:read", "orders:propose", "orders:approve", "tokens:manage"]
PERSONAL_TOKEN = ["stock:read", "documents:read", "orders:propose"]
RUN = "00000000-0000-0000-0000-0000000000ff"

ENDPOINTS = [
    ("GET", "/stock", None, "stock:read"),
    ("POST", "/chat", {"question": "gluten?"}, "documents:read"),
    ("POST", "/agent/order-runs", {"restaurant_id": str(TENANT)}, "orders:propose"),
    ("POST", f"/agent/order-runs/{RUN}/retry", None, "orders:propose"),
    ("POST", f"/agent/order-runs/{RUN}/decision", {"approved": True}, "orders:approve"),
]


@pytest.fixture
def http(monkeypatch, rsa_keys):
    monkeypatch.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
    return TestClient(app)  # no lifespan: a 403 is decided before the handler touches the database or the graph


def call(http, method, path, body, token):
    return http.request(method, path, json=body, headers={"Authorization": f"Bearer {token}"})


@pytest.mark.parametrize(("method", "path", "body", "required"), ENDPOINTS)
def test_every_scope_but_the_required_one_gets_403(http, make_token, method, path, body, required):
    token = make_token(TENANT, scope=" ".join(s for s in ALL if s != required))

    response = call(http, method, path, body, token)

    assert response.status_code == 403
    assert response.headers["WWW-Authenticate"] == f'Bearer error="insufficient_scope", scope="{required}"'


@pytest.mark.parametrize(("method", "path", "body", "required"), ENDPOINTS)
@pytest.mark.parametrize("scope_claim", [DROP, "", ALL, 42], ids=["missing", "empty", "list", "number"])
def test_missing_or_malformed_scope_claim_grants_nothing(http, make_token, method, path, body, required, scope_claim):
    token = make_token(TENANT, scope=scope_claim)

    assert call(http, method, path, body, token).status_code == 403


def test_personal_access_token_jwt_cannot_approve(http, make_token):
    token = make_token(TENANT, scope=" ".join(PERSONAL_TOKEN), token_id=str(uuid.uuid4()))

    response = call(http, "POST", f"/agent/order-runs/{RUN}/decision", {"approved": True}, token)

    assert response.status_code == 403


def _probe(monkeypatch, rsa_keys) -> TestClient:
    monkeypatch.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
    probe = FastAPI()

    @probe.get("/needs-stock")
    def needs_stock(principal: Principal = Depends(require_scope("stock:read"))) -> dict:
        return {"scopes": sorted(principal.scopes)}

    return TestClient(probe)


def test_required_scope_alone_is_enough(monkeypatch, rsa_keys, make_token):
    response = _probe(monkeypatch, rsa_keys).get(
        "/needs-stock", headers={"Authorization": f"Bearer {make_token(TENANT, scope='stock:read')}"})

    assert response.status_code == 200
    assert response.json() == {"scopes": ["stock:read"]}


def test_scope_string_is_split_on_whitespace_without_empty_entries(monkeypatch, rsa_keys, make_token):
    response = _probe(monkeypatch, rsa_keys).get(
        "/needs-stock", headers={"Authorization": f"Bearer {make_token(TENANT, scope='  stock:read   orders:propose ')}"})

    assert response.json() == {"scopes": ["orders:propose", "stock:read"]}


def test_scope_is_matched_exactly_not_as_prefix(monkeypatch, rsa_keys, make_token):
    response = _probe(monkeypatch, rsa_keys).get(
        "/needs-stock", headers={"Authorization": f"Bearer {make_token(TENANT, scope='stock:read:all stock')}"})

    assert response.status_code == 403
