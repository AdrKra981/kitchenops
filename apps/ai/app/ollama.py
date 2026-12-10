import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

from app.config import CONTEXT_MARGIN_TOKENS

logger = logging.getLogger(__name__)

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
    messages: list[dict[str, str]], *, model: str, num_ctx: int, format: str | dict | None = None, stream: bool = False
) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "stream": stream,
        "think": False,
        "options": {"temperature": 0, "num_ctx": num_ctx, "num_predict": MAX_GENERATED_TOKENS},
    }
    if format is not None:
        body["format"] = format
    return body


def _check_final_record(record: dict, num_ctx: int) -> tuple[int, int, int]:
    """Validate the last Ollama record; return prompt tokens, generated tokens and duration in ns."""
    if record.get("done_reason") != "stop":
        raise OllamaResponseError("Ollama did not finish normally; response may be incomplete")

    try:
        prompt_tokens = record["prompt_eval_count"]
        eval_count = record["eval_count"]
        duration_ns = record["total_duration"]
    except KeyError as exc:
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
    return prompt_tokens, eval_count, duration_ns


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
    prompt_tokens, eval_count, duration_ns = _check_final_record(data, num_ctx)
    try:
        content = data["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise OllamaResponseError("Ollama response is missing message content or usage metadata") from exc
    if not isinstance(content, str):
        raise OllamaResponseError("Ollama message content must be a string")

    return OllamaResponse(
        content=content, prompt_tokens=prompt_tokens, eval_count=eval_count,
        duration_s=duration_ns / 1_000_000_000,
    )


def chat_stream(
    messages: list[dict[str, str]], *, base_url: str, model: str, num_ctx: int,
    format: str | dict | None = None,
) -> Iterator[str | OllamaResponse]:
    """Yield text chunks followed by the validated response with full content."""
    chunks: list[str] = []
    final_record = None
    client = httpx.Client(timeout=300.0)
    try:
        request = client.build_request(
            "POST", f"{base_url.rstrip('/')}/api/chat",
            json=build_chat_request(messages, model=model, num_ctx=num_ctx, format=format, stream=True),
        )
        response = client.send(request, stream=True)
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            try:
                data = json.loads(line)
            except ValueError as exc:
                raise OllamaResponseError("Ollama stream line is not valid JSON") from exc
            if not isinstance(data, dict) or "error" in data:
                raise OllamaResponseError("Invalid Ollama stream response")
            done = data.get("done", False)
            if not isinstance(done, bool):
                raise OllamaResponseError("Ollama stream done flag must be a boolean")
            if "message" in data or not done:
                message = data.get("message")
                if not isinstance(message, dict) or not isinstance(message.get("content"), str):
                    raise OllamaResponseError("Ollama message content must be a string")
                content = message["content"]
                if content:
                    chunks.append(content)
                    yield content
            if done:
                final_record = data
                break
    except httpx.HTTPStatusError as exc:
        if exc.response.is_server_error:
            raise OllamaUnavailable(f"Ollama server error (HTTP {exc.response.status_code})") from exc
        raise
    except httpx.RequestError as exc:
        raise OllamaUnavailable(f"Ollama request failed ({type(exc).__name__})") from exc
    finally:
        logger.warning("DEBUG closing the Ollama connection after %d pieces", len(chunks))
        client.close()

    if final_record is None:
        raise OllamaResponseError("Ollama stream ended without a done record")
    prompt_tokens, eval_count, duration_ns = _check_final_record(final_record, num_ctx)

    yield OllamaResponse(
        content="".join(chunks), prompt_tokens=prompt_tokens, eval_count=eval_count,
        duration_s=duration_ns / 1_000_000_000,
   )
