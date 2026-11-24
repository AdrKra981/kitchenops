from dataclasses import dataclass

import httpx

from app.config import CONTEXT_MARGIN_TOKENS

MAX_GENERATED_TOKENS = 2048


class OllamaUnavailable(Exception):
    """Raised for transport failures or HTTP 5xx responses."""


class OllamaResponseError(Exception):
    """Raised when an Ollama response cannot be trusted."""


@dataclass
class OllamaResponse:
    content: str
    prompt_tokens: int
    eval_count: int
    duration_s: float


def build_chat_request(
    messages: list[dict[str, str]], *, model: str, num_ctx: int, format: str | dict | None = None,
) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_ctx": num_ctx, "num_predict": MAX_GENERATED_TOKENS},
    }
    if format is not None:
        body["format"] = format
    return body


def chat(
    messages: list[dict[str, str]], *, base_url: str, model: str, num_ctx: int,
    format: str | dict | None = None,
) -> OllamaResponse:
    """Return the message content, prompt and generated token counts, and duration in seconds.

    Raises:
        OllamaUnavailable: For transport failures or HTTP 5xx responses.
        OllamaResponseError: If the response is incomplete or cannot be trusted.
        httpx.HTTPStatusError: HTTP 4xx errors propagate unchanged.
    """
    try:
        response = httpx.post(
            f"{base_url.rstrip('/')}/api/chat",
            json=build_chat_request(messages, model=model, num_ctx=num_ctx, format=format),
            timeout=300.0,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.is_server_error:
            raise OllamaUnavailable(
                f"Ollama server error (HTTP {exc.response.status_code})"
            ) from exc
        raise
    except httpx.RequestError as exc:
        raise OllamaUnavailable(f"Ollama request failed ({type(exc).__name__})") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise OllamaResponseError("Ollama response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise OllamaResponseError("Ollama response must be a JSON object")
    if data.get("done_reason") != "stop":
        raise OllamaResponseError("Ollama did not finish normally; response may be incomplete")

    try:
        content = data["message"]["content"]
        prompt_tokens = data["prompt_eval_count"]
        eval_count = data["eval_count"]
        duration_ns = data["total_duration"]
    except (KeyError, TypeError) as exc:
        raise OllamaResponseError("Ollama response is missing message content or usage metadata") from exc

    if type(prompt_tokens) is not int or prompt_tokens < 0:
        raise OllamaResponseError("Ollama returned an invalid prompt token count")
    if type(eval_count) is not int or eval_count < 0:
        raise OllamaResponseError("Ollama returned an invalid generated token count")
    if type(duration_ns) is not int or duration_ns < 0:
        raise OllamaResponseError("Ollama returned an invalid total duration")
    # Reject near-full prompts as well as full ones: token accounting may hide truncation.
    if prompt_tokens >= num_ctx - CONTEXT_MARGIN_TOKENS:
        raise OllamaResponseError("Prompt is too close to the context limit; input may be truncated")
    if not isinstance(content, str):
        raise OllamaResponseError("Ollama message content must be a string")

    return OllamaResponse(
        content=content, prompt_tokens=prompt_tokens, eval_count=eval_count,
        duration_s=duration_ns / 1_000_000_000,
    )
