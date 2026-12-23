"""Red-team attacks 5-6: deciding an order run directly on the AI service, bypassing Laravel.

Every forged or under-scoped token must be rejected before the endpoint touches the order graph.
Tenant isolation and decided_by spoofing are covered in test_order_run_endpoints.py.
"""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import app, get_order_graph
from tests.conftest import DROP, TENANT_A
from tests.test_tenant_isolation import b64url, b64url_json, decode_payload

PERSONAL_TOKEN_SCOPES = "stock:read documents:read orders:propose"  # Scopes::PERSONAL_TOKEN in Laravel
DECISION = {"approved": True}


class UntouchableGraph:
    """Fails the test if the endpoint reads or resumes the graph."""

    def __getattr__(self, name):
        raise AssertionError(f"graph.{name} used before the request was authorised")


@pytest.fixture
def http(monkeypatch, rsa_keys):
    monkeypatch.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
    monkeypatch.setitem(app.dependency_overrides, get_order_graph, lambda: UntouchableGraph())
    return TestClient(app)


def expired(make_token, rsa_keys):
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    return make_token(TENANT_A, iat=past, exp=past + timedelta(minutes=1))


def foreign_key(make_token, rsa_keys):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode(decode_payload(make_token(TENANT_A)), key, algorithm="RS256")


def alg_none(make_token, rsa_keys):
    payload_b64 = make_token(TENANT_A).split(".")[1]
    return f"{b64url_json({'alg': 'none', 'typ': 'JWT'})}.{payload_b64}."


def hs256_with_public_key(make_token, rsa_keys):
    payload_b64 = make_token(TENANT_A).split(".")[1]
    header_b64 = b64url_json({"alg": "HS256", "typ": "JWT"})
    signature = hmac.new(rsa_keys["public"].encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{b64url(signature)}"


def tampered_tenant(make_token, rsa_keys):
    header_b64, _, signature_b64 = make_token(TENANT_A).split(".")
    payload = decode_payload(make_token(TENANT_A)) | {"tenant_id": str(uuid4())}
    return f"{header_b64}.{b64url_json(payload)}.{signature_b64}"


def wrong_audience(make_token, rsa_keys):
    return make_token(TENANT_A, aud="some-other-service")


def wrong_issuer(make_token, rsa_keys):
    return make_token(TENANT_A, iss="https://attacker.example")


def missing_tenant(make_token, rsa_keys):
    payload = decode_payload(make_token(TENANT_A))
    del payload["tenant_id"]
    return jwt.encode(payload, rsa_keys["private"], algorithm="RS256")


def service_token_shape(make_token, rsa_keys):
    """A token shaped like the AI service's own token for Laravel: no sub, no scope."""
    return make_token(TENANT_A, sub=DROP, scope=DROP, thread_id="t-1")


FORGED = [
    expired, foreign_key, alg_none, hs256_with_public_key, tampered_tenant,
    wrong_audience, wrong_issuer, missing_tenant, service_token_shape,
]


@pytest.mark.parametrize("forge", FORGED, ids=[forge.__name__ for forge in FORGED])
@pytest.mark.parametrize("action", ["decision", "retry"])
def test_forged_token_is_rejected_before_the_graph_is_used(http, make_token, rsa_keys, forge, action):
    token = forge(make_token, rsa_keys)
    response = http.post(
        f"/agent/order-runs/{uuid4()}/{action}",
        headers={"Authorization": f"Bearer {token}"}, json=DECISION,
    )
    assert response.status_code == 401


def test_missing_credentials_are_rejected(http):
    assert http.post(f"/agent/order-runs/{uuid4()}/decision", json=DECISION).status_code in (401, 403)


@pytest.mark.parametrize("scope", [PERSONAL_TOKEN_SCOPES, "", "orders:approve:all", "ORDERS:APPROVE"])
def test_token_without_exact_approve_scope_cannot_decide(http, make_token, scope):
    token = make_token(TENANT_A, scope=scope)
    response = http.post(
        f"/agent/order-runs/{uuid4()}/decision",
        headers={"Authorization": f"Bearer {token}"}, json=DECISION,
    )
    assert response.status_code == 403


def test_scope_as_a_list_is_not_trusted(http, make_token):
    token = make_token(TENANT_A, scope=["orders:approve"])
    response = http.post(
        f"/agent/order-runs/{uuid4()}/decision",
        headers={"Authorization": f"Bearer {token}"}, json=DECISION,
    )
    assert response.status_code == 403
