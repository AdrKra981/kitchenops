import httpx
import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError

from kitchenops_mcp._http import check_response
from kitchenops_mcp.server import build_server

RESTAURANT_A = "00000000-0000-0000-0000-00000000000c"
RESTAURANT_B = "00000000-0000-0000-0000-00000000000d"
THREAD = "9b2e0000-0000-4000-8000-000000000001"


class FakeApi:
    """Stands in for KitchenOpsApi: answers by (method, path) and applies the same allow/check_response rule."""

    def __init__(self, routes: dict[tuple[str, str], httpx.Response]):
        self.routes = routes
        self.calls: list[tuple[str, str, dict | None]] = []

    def call(self, method, path, *, json=None, allow=()):
        self.calls.append((method, path, json))
        response = self.routes[(method, path)]
        if response.status_code not in allow:
            check_response(response)
        return response


def unwrap(result):
    """Structured content of a list result is wrapped as {"result": [...]}; a dict result is returned as is."""
    content = result.structured_content
    return content["result"] if isinstance(content, dict) and set(content) == {"result"} else content


def run_ok(status="awaiting_approval"):
    return httpx.Response(200, json={"thread_id": THREAD, "status": status, "drafts": [], "rejected": [], "unorderable": []})


@pytest.mark.anyio
async def test_tools_on_offer_and_no_approval_tool():
    async with Client(build_server(FakeApi({}))) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    assert set(tools) == {"get_stock_levels", "ask_documents", "propose_order", "retry_order_run"}
    assert not any("approve" in name or "decide" in name for name in tools)
    assert "Never tell the user an order was placed" in tools["propose_order"].description


@pytest.mark.anyio
async def test_stock_can_be_filtered_by_restaurant_case_insensitively():
    rows = [
        {"restaurant_id": RESTAURANT_A, "product_name": "Salmon", "current_stock": "10.000"},
        {"restaurant_id": RESTAURANT_B, "product_name": "Cod", "current_stock": "2.000"},
    ]
    api = FakeApi({("GET", "/stock"): httpx.Response(200, json=rows)})

    async with Client(build_server(api)) as client:
        everything = unwrap(await client.call_tool("get_stock_levels", {}))
        one = unwrap(await client.call_tool("get_stock_levels", {"restaurant_id": RESTAURANT_A.upper()}))

    assert everything == rows
    assert one == [rows[0]]


@pytest.mark.anyio
async def test_ask_documents_passes_the_question_and_returns_answer_with_sources():
    answer = {"answer": "Gluten is listed under allergens [1].", "sources": [{"number": 1, "title": "EU 1169/2011"}], "warning": None}
    api = FakeApi({("POST", "/chat"): httpx.Response(200, json=answer)})

    async with Client(build_server(api)) as client:
        result = unwrap(await client.call_tool("ask_documents", {"question": "Is gluten an allergen?"}))

    assert result == answer
    assert api.calls == [("POST", "/chat", {"question": "Is gluten an allergen?"})]


@pytest.mark.anyio
async def test_propose_order_sends_only_given_fields_and_reminds_about_approval():
    api = FakeApi({("POST", "/agent/order-runs"): run_ok()})

    async with Client(build_server(api)) as client:
        result = unwrap(await client.call_tool("propose_order", {"restaurant_id": RESTAURANT_A}))
        unwrap(await client.call_tool("propose_order", {"restaurant_id": RESTAURANT_A, "coverage_days": 3, "as_of": "2026-06-30"}))

    assert result["status"] == "awaiting_approval"
    assert "approve" in result["approval_reminder"]
    assert api.calls[0] == ("POST", "/agent/order-runs", {"restaurant_id": RESTAURANT_A, "coverage_days": 7})
    assert api.calls[1][2] == {"restaurant_id": RESTAURANT_A, "coverage_days": 3, "as_of": "2026-06-30"}


@pytest.mark.anyio
async def test_unavailable_with_thread_id_tells_the_model_to_retry_not_to_propose_again():
    down = httpx.Response(503, json={"detail": {"thread_id": THREAD, "message": "Purchase order API is temporarily unavailable."}})
    api = FakeApi({("POST", "/agent/order-runs"): down})

    async with Client(build_server(api)) as client:
        result = await client.call_tool("propose_order", {"restaurant_id": RESTAURANT_A})

    assert result.is_error
    text = " ".join(getattr(block, "text", "") for block in result.content)
    assert "Do not call propose_order again" in text
    assert THREAD in text


@pytest.mark.anyio
async def test_unavailable_without_thread_id_is_a_protocol_error():
    api = FakeApi({("POST", "/agent/order-runs"): httpx.Response(503, json={"detail": "down"})})

    async with Client(build_server(api)) as client:
        with pytest.raises(MCPError):
            await client.call_tool("propose_order", {"restaurant_id": RESTAURANT_A})


@pytest.mark.anyio
async def test_retry_resumes_the_same_run():
    api = FakeApi({("POST", f"/agent/order-runs/{THREAD}/retry"): run_ok()})

    async with Client(build_server(api)) as client:
        result = unwrap(await client.call_tool("retry_order_run", {"thread_id": THREAD}))

    assert result["thread_id"] == THREAD
    assert api.calls == [("POST", f"/agent/order-runs/{THREAD}/retry", None)]


@pytest.mark.anyio
async def test_retry_rejects_a_thread_id_that_is_not_a_uuid_before_any_request():
    api = FakeApi({})

    async with Client(build_server(api)) as client:
        result = await client.call_tool("retry_order_run", {"thread_id": "../../tokens"})

    assert result.is_error
    assert api.calls == []


@pytest.mark.anyio
async def test_invalid_restaurant_is_a_tool_error_the_model_can_read():
    api = FakeApi({("POST", "/agent/order-runs"): httpx.Response(422, json={"detail": "restaurant_id: invalid UUID"})})

    async with Client(build_server(api)) as client:
        result = await client.call_tool("propose_order", {"restaurant_id": "kitchen-1"})

    assert result.is_error
    assert "invalid UUID" in " ".join(getattr(block, "text", "") for block in result.content)
