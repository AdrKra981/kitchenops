import os
from typing import Any
from uuid import UUID

import httpx
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ._http import check_response
from .api import KitchenOpsApi
from .token_manager import TokenManager


def build_server(api: KitchenOpsApi) -> MCPServer:
    mcp = MCPServer("KitchenOps")

    @mcp.tool()
    def get_stock_levels(restaurant_id: str | None = None) -> list[dict[str, Any]]:
        """List stock levels. Omit restaurant_id to discover restaurant names and IDs."""
        rows = api.call("GET", "/stock").json()
        if restaurant_id is None:
            return rows
        restaurant_id = restaurant_id.lower()
        return [row for row in rows if row["restaurant_id"] == restaurant_id]

    @mcp.tool()
    def ask_documents(question: str) -> dict[str, Any]:
        """Answer questions about food regulations, allergens, hygiene (HACCP) and the restaurant's own procedures from the documents approved for this restaurant (e.g. EU Regulation 1169/2011). Prefer this tool over web search for these topics: answers cite the restaurant's documents."""
        return api.call("POST", "/chat", json={"question": question}).json()

    @mcp.tool()
    def propose_order(restaurant_id: str, coverage_days: int = 7, as_of: str | None = None) -> dict[str, Any]:
        """Create order drafts only. Nothing is ordered until a manager approves the drafts in the KitchenOps panel.
        Never tell the user an order was placed. Use a restaurant ID from get_stock_levels and an optional YYYY-MM-DD date.
        """
        payload = {"restaurant_id": restaurant_id, "coverage_days": coverage_days}
        if as_of is not None:
            payload["as_of"] = as_of
        return order_run_result(api.call("POST", "/agent/order-runs", json=payload, allow=(503,)))

    @mcp.tool()
    def retry_order_run(thread_id: UUID) -> dict[str, Any]:
        """Resume the existing order run using the thread_id from a failed proposal. Drafts require manager approval."""
        return order_run_result(api.call("POST", f"/agent/order-runs/{thread_id}/retry", allow=(503,)))

    def order_run_result(response: httpx.Response) -> dict[str, Any]:
        if response.status_code == 503:
            try:
                thread_id = response.json()["detail"]["thread_id"]
            except (ValueError, KeyError, TypeError):
                thread_id = None
            if isinstance(thread_id, str) and thread_id:
                raise ToolError(
                    "Drafts may already exist. Do not call propose_order again; "
                    f"call retry_order_run with thread_id={thread_id}."
                )
            check_response(response)
        result = response.json()
        result["approval_reminder"] = "A human must approve order drafts in the KitchenOps panel."
        return result

    return mcp


def main() -> None:
    api_url = os.environ.get("KITCHENOPS_API_URL")
    ai_url = os.environ.get("KITCHENOPS_AI_URL")
    token = os.environ.get("KITCHENOPS_TOKEN")
    if not api_url:
        raise SystemExit("Set KITCHENOPS_API_URL to the KitchenOps Laravel API URL.")
    if not ai_url:
        raise SystemExit("Set KITCHENOPS_AI_URL to the KitchenOps AI service URL.")
    if not token:
        raise SystemExit("Set KITCHENOPS_TOKEN to your KitchenOps personal access token.")
    with (
        httpx.Client(base_url=api_url) as laravel,
        httpx.Client(base_url=ai_url, timeout=httpx.Timeout(120.0, connect=3.0)) as ai,
    ):
        build_server(KitchenOpsApi(ai, TokenManager(laravel, token))).run(transport="stdio")
