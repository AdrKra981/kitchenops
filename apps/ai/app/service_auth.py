from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID

import jwt

from app.config import get_settings


@lru_cache
def get_service_private_key() -> str:
    settings = get_settings()
    key_path = settings.service_jwt_private_key_path

    if not key_path.is_file():
        raise RuntimeError(f"AI Service private key not found or not readable: {key_path}")
    return key_path.read_text(encoding="utf-8")


def sign_service_token(tenant_id: UUID, thread_id: str, *, now: datetime | None = None) -> str:
    if now is None:
        now = datetime.now(UTC)
    elif now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    if not thread_id.strip(): 
        raise ValueError("thread_id can't be empty or white space only")

    settings = get_settings()
    payload = {
        "iss": settings.service_jwt_issuer,
        "aud": settings.service_jwt_audience,
        "tenant_id": str(tenant_id),
        "thread_id": thread_id,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(seconds=settings.service_jwt_ttl_seconds),
    }
    return jwt.encode(payload, get_service_private_key(), algorithm="RS256")
