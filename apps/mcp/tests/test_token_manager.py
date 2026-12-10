import httpx
import pytest
from mcp.shared.exceptions import MCPError

from kitchenops_mcp import token_manager
from kitchenops_mcp.token_manager import TokenManager

from .helpers import LARAVEL, PAT, Recorder, client, error_message, exchange_ok


@pytest.fixture
def clock(monkeypatch):
    now = {"value": 1000.0}
    monkeypatch.setattr(token_manager.time, "monotonic", lambda: now["value"])
    return now


def test_first_call_exchanges_the_pat_and_later_calls_reuse_the_jwt(clock):
    laravel = Recorder(exchange_ok("jwt-1"))
    tokens = TokenManager(client(LARAVEL, laravel), PAT)

    assert tokens.get_jwt() == "jwt-1"
    assert tokens.get_jwt() == "jwt-1"

    assert len(laravel.requests) == 1
    request = laravel.requests[0]
    assert (request.method, str(request.url)) == ("POST", f"{LARAVEL}/api/tokens/exchange")
    assert request.headers["Authorization"] == f"Bearer {PAT}"


def test_jwt_is_renewed_when_less_than_30_seconds_remain(clock):
    laravel = Recorder(exchange_ok("jwt-1", 300), exchange_ok("jwt-2", 300))
    tokens = TokenManager(client(LARAVEL, laravel), PAT)

    tokens.get_jwt()
    clock["value"] += 269
    assert tokens.get_jwt() == "jwt-1"
    clock["value"] += 2
    assert tokens.get_jwt() == "jwt-2"


def test_rejected_pat_is_a_protocol_error_with_a_hint(clock):
    tokens = TokenManager(client(LARAVEL, Recorder(httpx.Response(401, json={"code": "token_revoked"}))), PAT)

    with pytest.raises(MCPError) as excinfo:
        tokens.get_jwt()

    assert "new token" in error_message(excinfo.value)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json=["token"]),
        httpx.Response(200, json={"expires_in": 300}),
        httpx.Response(200, json={"token": "", "expires_in": 300}),
        httpx.Response(200, json={"token": "jwt", "expires_in": "300"}),
        httpx.Response(200, json={"token": "jwt", "expires_in": 0}),
        httpx.Response(200, json={"token": "jwt", "expires_in": True}),
    ],
    ids=["text", "list", "no-token", "empty-token", "ttl-string", "ttl-zero", "ttl-bool"],
)
def test_malformed_exchange_response_is_a_protocol_error(clock, response):
    tokens = TokenManager(client(LARAVEL, Recorder(response)), PAT)

    with pytest.raises(MCPError):
        tokens.get_jwt()


def test_redirect_on_exchange_is_not_followed(clock):
    laravel = Recorder(httpx.Response(302, headers={"Location": "http://evil.test/steal"}))
    tokens = TokenManager(client(LARAVEL, laravel), PAT)

    with pytest.raises(MCPError):
        tokens.get_jwt()

    assert [request.url.host for request in laravel.requests] == ["laravel.test"]


def test_connection_failure_is_a_protocol_error(clock):
    tokens = TokenManager(client(LARAVEL, Recorder(httpx.ConnectError("refused"))), PAT)

    with pytest.raises(MCPError):
        tokens.get_jwt()


def test_invalidating_a_stale_jwt_keeps_the_fresh_one(clock):
    laravel = Recorder(exchange_ok("jwt-1"), exchange_ok("jwt-2"))
    tokens = TokenManager(client(LARAVEL, laravel), PAT)
    stale = tokens.get_jwt()
    tokens.invalidate(stale)
    fresh = tokens.get_jwt()

    tokens.invalidate(stale)  # a late 401 for a request sent with the old token

    assert tokens.get_jwt() == fresh == "jwt-2"
    assert len(laravel.requests) == 2


def test_client_without_absolute_base_url_is_rejected():
    with pytest.raises(ValueError):
        TokenManager(httpx.Client(), PAT)
