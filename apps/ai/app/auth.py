from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
import logging
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

security = HTTPBearer()


@dataclass(frozen=True)
class Principal:
    tenant_id: uuid.UUID
    user_id: str
    scopes: frozenset[str]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache
def get_public_key() -> str:
    """Read the JWT RSA public key once and cache the result.

    Raises RuntimeError if the key file does not exist or is not readable.
    """
    settings = get_settings()
    key_path = settings.jwt_public_key_path
    if not key_path.is_file():
        raise RuntimeError(f"JWT public key not found or not readable: {key_path}")
    return key_path.read_text(encoding="utf-8")


def get_principal(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    settings: Settings = Depends(get_settings),
) -> Principal:
    """Return the tenant and user identified by a verified JWT."""
    token = credentials.credentials
    public_key = get_public_key()

    try:
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "tenant_id"]},
        )
    except jwt.InvalidTokenError as exc:
        logger.warning("JWT validation failed: %s", exc)
        raise _unauthorized() from exc

    try:
        tenant_id = uuid.UUID(str(payload["tenant_id"]))
    except (ValueError, TypeError) as exc:
        logger.warning("Invalid tenant_id in JWT payload: %s", exc)
        raise _unauthorized() from exc

    user_id = payload["sub"]
    if not isinstance(user_id, str) or not user_id.strip():
        logger.warning("Invalid sub in JWT payload")
        raise _unauthorized()
    scope = payload.get("scope", "")
    scopes = frozenset(filter(None, scope.split(" "))) if isinstance(scope, str) else frozenset()
    return Principal(tenant_id=tenant_id, user_id=user_id, scopes=scopes)


def require_scope(scope: str) -> Callable[..., Principal]:
    def check_scope(principal: Principal = Depends(get_principal)) -> Principal:
        if scope not in principal.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient scope",
                headers={"WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{scope}"'},
            )
        return principal

    return check_scope
