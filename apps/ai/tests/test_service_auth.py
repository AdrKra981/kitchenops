import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app import service_auth
from app.config import get_settings
from app.service_auth import get_service_private_key, sign_service_token

TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
THREAD = "8f14e45f-ceea-467a-9575-6a1b2c3d4e5f"
FIXED_NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


@pytest.fixture
def private_key(rsa_keys, monkeypatch):
    monkeypatch.setattr(service_auth, "get_service_private_key", lambda: rsa_keys["private"])
    return rsa_keys["private"]


def _decode(token: str, public_key: str, **options) -> dict:
    settings = get_settings()
    return jwt.decode(
        token,
        public_key,
        algorithms=["RS256"],
        audience=settings.service_jwt_audience,
        issuer=settings.service_jwt_issuer,
        **options,
    )


def test_token_carries_claims_from_adr_014(private_key, rsa_keys):
    payload = _decode(sign_service_token(TENANT, THREAD), rsa_keys["public"])

    assert payload["iss"] == "kitchenops-ai"
    assert payload["aud"] == "kitchenops-api"
    assert payload["tenant_id"] == str(TENANT)
    assert payload["thread_id"] == THREAD


def test_token_lifetime_equals_configured_ttl(private_key, rsa_keys):
    token = sign_service_token(TENANT, THREAD, now=FIXED_NOW)
    payload = _decode(token, rsa_keys["public"], options={"verify_exp": False, "verify_nbf": False, "verify_iat": False})

    ttl = get_settings().service_jwt_ttl_seconds
    assert payload["iat"] == payload["nbf"] == int(FIXED_NOW.timestamp())
    assert payload["exp"] - payload["iat"] == ttl


def test_token_expires_after_ttl(private_key, rsa_keys):
    signed_long_ago = datetime.now(UTC) - timedelta(seconds=get_settings().service_jwt_ttl_seconds + 1)
    token = sign_service_token(TENANT, THREAD, now=signed_long_ago)

    with pytest.raises(jwt.ExpiredSignatureError):
        _decode(token, rsa_keys["public"])


def test_service_token_is_rejected_where_a_user_token_is_expected(private_key, rsa_keys):
    settings = get_settings()
    token = sign_service_token(TENANT, THREAD)

    with pytest.raises(jwt.InvalidAudienceError):
        jwt.decode(
            token,
            rsa_keys["public"],
            algorithms=["RS256"],
            audience=settings.jwt_audience,
            issuer=settings.service_jwt_issuer,
        )


def test_naive_now_is_rejected(private_key):
    with pytest.raises(ValueError):
        sign_service_token(TENANT, THREAD, now=datetime(2026, 12, 4, 10, 0))


@pytest.mark.parametrize("thread_id", ["", "   "])
def test_blank_thread_id_is_rejected(private_key, thread_id):
    with pytest.raises(ValueError):
        sign_service_token(TENANT, thread_id)


def test_missing_private_key_file_fails_loudly(tmp_path, monkeypatch):
    settings = get_settings().model_copy(update={"service_jwt_private_key_path": tmp_path / "missing.pem"})
    monkeypatch.setattr(service_auth, "get_settings", lambda: settings)
    get_service_private_key.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="missing.pem"):
            get_service_private_key()
    finally:
        get_service_private_key.cache_clear()
