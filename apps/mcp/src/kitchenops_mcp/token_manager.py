import time
from threading import Lock

import httpx
from mcp.shared.exceptions import MCPError

from ._http import check_response, require_base_url, send


class TokenManager:
    def __init__(self, client: httpx.Client, pat: str) -> None:
        require_base_url(client)
        self._client = client
        self._pat = pat
        self._jwt: str | None = None
        self._expires_at = 0.0
        self._lock = Lock()

    def get_jwt(self) -> str:
        with self._lock:
            now = time.monotonic()
            if self._jwt is not None and self._expires_at - now >= 30:
                return self._jwt

            response = send(self._client, "POST", "/api/tokens/exchange", self._pat)
            if response.status_code == 401:
                raise MCPError(-32000, "Authentication failed. Generate a new token in the KitchenOps panel.")
            check_response(response)

            try:
                payload = response.json()
            except ValueError:
                payload = None
            if not isinstance(payload, dict):
                raise MCPError(-32000, "Invalid token exchange response: expected a JSON object.")
            token = payload.get("token")
            ttl = payload.get("expires_in")
            if not isinstance(token, str) or not token:
                raise MCPError(-32000, "Invalid token exchange response: expected a bearer token.")
            if type(ttl) is not int or ttl <= 0:
                raise MCPError(-32000, "Invalid token exchange response: expected a positive integer expires_in.")
            self._expires_at = now + ttl
            self._jwt = token
            return token

    def invalidate(self, used_jwt: str) -> None:
        with self._lock:
            if self._jwt == used_jwt:
                self._jwt = None
