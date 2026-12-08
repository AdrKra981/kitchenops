import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import get_settings

TENANT_A = uuid.UUID("00000000-0000-0000-0000-00000000000a")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-00000000000b")
# A login token carries every scope (Laravel Scopes::ALL); tests override "scope" to narrow it.
LOGIN_SCOPES = "stock:read documents:read orders:propose orders:approve tokens:manage"
# Pass as an override value to leave a claim out of the token, e.g. make_token(TENANT_A, scope=DROP).
DROP = object()


@pytest.fixture(scope="session")
def rsa_keys() -> dict[str, str]:
    """Throwaway key pair for tests; the AI service never sees the real private key."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return {"private": private_pem, "public": public_pem}


@pytest.fixture(scope="session")
def client(rsa_keys):
    from app.main import app

    with pytest.MonkeyPatch.context() as mp:
        # auth.py: used by get_tenant_id at request time; main.py: used by lifespan at startup
        mp.setattr("app.auth.get_public_key", lambda: rsa_keys["public"])
        mp.setattr("app.main.get_public_key", lambda: rsa_keys["public"])
        with TestClient(app) as c:
            yield c


@pytest.fixture
def make_token(rsa_keys):
    """Factory: make_token(TENANT_A) or make_token(TENANT_A, exp=...) to override claims."""
    settings = get_settings()

    def _make(tenant_id: uuid.UUID, **overrides) -> str:
        now = datetime.now(timezone.utc)
        payload = {
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "sub": str(uuid.uuid4()),
            "tenant_id": str(tenant_id),
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "scope": LOGIN_SCOPES,
            **overrides,
        }
        payload = {key: value for key, value in payload.items() if value is not DROP}
        return jwt.encode(payload, rsa_keys["private"], algorithm="RS256")

    return _make
