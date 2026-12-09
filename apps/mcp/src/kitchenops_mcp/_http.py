import httpx
from mcp.server.mcpserver.exceptions import ToolError
from mcp.shared.exceptions import MCPError


def require_base_url(client: httpx.Client) -> None:
    if client.base_url.scheme not in ("http", "https") or not client.base_url.host:
        raise ValueError("The KitchenOps client requires an absolute HTTP(S) base_url.")


def send(client: httpx.Client, method: str, path: str, bearer: str, *, json: dict | None = None) -> httpx.Response:
    try:
        return client.request(
            method, path, json=json, headers={"Authorization": f"Bearer {bearer}"},
            auth=None, follow_redirects=False,
        )
    except httpx.TransportError as exc:
        raise MCPError(-32000, "Could not communicate with the KitchenOps API.") from exc


def check_response(response: httpx.Response) -> None:
    status = response.status_code
    if response.is_success:
        return
    if status in (404, 422):
        raise ToolError(f"HTTP {status}: {response.text}")
    if status == 403:
        raise MCPError(-32000, "Permission denied by KitchenOps (HTTP 403).")
    if status == 429:
        raise MCPError(-32000, "KitchenOps rate limit exceeded (HTTP 429). Try again later.")
    raise MCPError(-32000, f"KitchenOps request failed (HTTP {status}).")
