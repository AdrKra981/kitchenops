import json

import httpx

LARAVEL = "http://laravel.test"
AI = "http://ai.test"
PAT = "kops_" + "a" * 64


def error_message(exc: BaseException) -> str:
    """MCPError keeps its message in an attribute; fall back to str() so the helper survives SDK changes."""
    return str(getattr(exc, "message", None) or getattr(getattr(exc, "error", None), "message", None) or exc)


class Recorder:
    """httpx transport handler that answers from a list (responses or callables) and records every request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response(request) if callable(response) else response


def exchange_ok(token: str = "jwt-1", expires_in: int = 300) -> httpx.Response:
    return httpx.Response(200, json={"token": token, "token_type": "Bearer", "expires_in": expires_in})


def client(base_url: str, recorder: Recorder) -> httpx.Client:
    return httpx.Client(base_url=base_url, transport=httpx.MockTransport(recorder))


def body(request: httpx.Request):
    return json.loads(request.content) if request.content else None
