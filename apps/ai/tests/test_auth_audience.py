import uuid

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth import Principal, get_principal

TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")


def _probe_client(monkeypatch, rsa_keys) -> TestClient:
    monkeypatch.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
    probe = FastAPI()

    @probe.get("/whoami")
    def whoami(principal: Principal = Depends(get_principal)) -> dict:
        return {"tenant_id": str(principal.tenant_id), "user_id": principal.user_id}

    return TestClient(probe)


def test_user_token_with_audience_list_is_accepted(monkeypatch, rsa_keys, make_token):
    client = _probe_client(monkeypatch, rsa_keys)
    token = make_token(TENANT, aud=["kitchenops-api", "kitchenops-ai"], sub="user-1")

    response = client.get("/whoami", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json() == {"tenant_id": str(TENANT), "user_id": "user-1"}


def test_audience_list_without_the_ai_service_is_rejected(monkeypatch, rsa_keys, make_token):
    client = _probe_client(monkeypatch, rsa_keys)
    token = make_token(TENANT, aud=["kitchenops-api"])

    assert client.get("/whoami", headers={"Authorization": f"Bearer {token}"}).status_code == 401
