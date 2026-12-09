import httpx
from mcp.shared.exceptions import MCPError

from ._http import check_response, require_base_url, send
from .token_manager import TokenManager


class KitchenOpsApi:
    def __init__(self, ai_client: httpx.Client, token_manager: TokenManager) -> None:
        require_base_url(ai_client)
        self._tokens = token_manager
        self._client = ai_client

    def call(
        self, method: str, path: str, *, json: dict | None = None, allow: tuple[int, ...] = ()
    ) -> httpx.Response:
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise ValueError("KitchenOps requests require an absolute API path such as /stock.")
        for _ in range(2):
            used_jwt = self._tokens.get_jwt()
            response = send(self._client, method, path, used_jwt, json=json)
            if response.status_code != 401:
                if response.status_code not in allow:
                    check_response(response)
                return response
            self._tokens.invalidate(used_jwt)
        raise MCPError(-32000, "KitchenOps rejected the refreshed JWT (HTTP 401).")
