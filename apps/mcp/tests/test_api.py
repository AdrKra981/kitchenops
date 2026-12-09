import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from mcp.shared.exceptions import MCPError

from kitchenops_mcp.api import KitchenOpsApi
from kitchenops_mcp.token_manager import TokenManager

from .helpers import AI, LARAVEL, PAT, Recorder, body, client, exchange_ok


def make_api(ai: Recorder, laravel: Recorder | None = None) -> tuple[KitchenOpsApi, Recorder]:
    laravel = laravel or Recorder(exchange_ok("jwt-1"), exchange_ok("jwt-2"), exchange_ok("jwt-3"))
    return KitchenOpsApi(client(AI, ai), TokenManager(client(LARAVEL, laravel), PAT)), laravel


def test_call_goes_to_the_ai_service_with_jwt_and_json():
    ai = Recorder(httpx.Response(200, json={"ok": True}))
    api, laravel = make_api(ai)

    response = api.call("POST", "/agent/order-runs", json={"restaurant_id": "r-1"})

    assert response.json() == {"ok": True}
    request = ai.requests[0]
    assert str(request.url) == f"{AI}/agent/order-runs"
    assert request.headers["Authorization"] == "Bearer jwt-1"
    assert body(request) == {"restaurant_id": "r-1"}
    assert [str(r.url) for r in laravel.requests] == [f"{LARAVEL}/api/tokens/exchange"]


def test_pat_is_never_sent_to_the_ai_service():
    ai = Recorder(httpx.Response(200, json=[]))
    api, _ = make_api(ai)

    api.call("GET", "/stock")

    assert PAT not in ai.requests[0].headers["Authorization"]


def test_401_triggers_one_renewal_and_retry_with_the_new_jwt():
    ai = Recorder(httpx.Response(401), httpx.Response(200, json=[]))
    api, laravel = make_api(ai)

    api.call("GET", "/stock")

    assert [r.headers["Authorization"] for r in ai.requests] == ["Bearer jwt-1", "Bearer jwt-2"]
    assert len(laravel.requests) == 2


def test_second_401_fails_and_forgets_the_jwt():
    ai = Recorder(httpx.Response(401), httpx.Response(401), httpx.Response(200, json=[]))
    api, laravel = make_api(ai)

    with pytest.raises(MCPError):
        api.call("GET", "/stock")
    api.call("GET", "/stock")

    assert ai.requests[-1].headers["Authorization"] == "Bearer jwt-3"
    assert len(laravel.requests) == 3


@pytest.mark.parametrize("path", ["http://evil.test/stock", "https://evil.test/x", "//evil.test/x", "\\\\evil\\x", ""])
def test_only_relative_paths_are_allowed(path):
    ai = Recorder()
    api, laravel = make_api(ai)

    with pytest.raises(ValueError):
        api.call("GET", path)

    assert ai.requests == [] and laravel.requests == []


def test_redirect_is_not_followed_so_the_jwt_stays_home():
    ai = Recorder(httpx.Response(307, headers={"Location": "http://evil.test/stock"}))
    api, _ = make_api(ai)

    with pytest.raises(MCPError):
        api.call("GET", "/stock")

    assert [r.url.host for r in ai.requests] == ["ai.test"]


@pytest.mark.parametrize("status", [404, 422])
def test_errors_the_model_can_fix_are_tool_errors_with_details(status):
    ai = Recorder(httpx.Response(status, json={"detail": "restaurant_id: invalid UUID"}))
    api, _ = make_api(ai)

    with pytest.raises(ToolError) as excinfo:
        api.call("POST", "/agent/order-runs", json={"restaurant_id": "nope"})

    assert "invalid UUID" in str(excinfo.value)


@pytest.mark.parametrize("status", [403, 409, 429, 500, 503])
def test_errors_the_model_cannot_fix_are_protocol_errors(status):
    ai = Recorder(httpx.Response(status))
    api, _ = make_api(ai)

    with pytest.raises(MCPError):
        api.call("GET", "/stock")


def test_connection_failure_to_the_ai_service_is_a_protocol_error():
    ai = Recorder(httpx.ConnectError("refused"))
    api, _ = make_api(ai)

    with pytest.raises(MCPError):
        api.call("GET", "/stock")
