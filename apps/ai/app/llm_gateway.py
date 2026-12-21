import logging
import random
import time
from dataclasses import dataclass

import httpx

from app import ollama

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CallPolicy:
    timeout_s: float
    max_attempts: int
    base_delay_s: float
    max_delay_s: float
    fallback_models: tuple[str, ...] = ()

    def __post_init__(self):
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        if self.base_delay_s < 0 or self.max_delay_s < 0:
            raise ValueError("Delays cannot be negative")
        if self.base_delay_s > self.max_delay_s:
            raise ValueError("base_delay_s cannot exceed max_delay_s")
        if len(set(self.fallback_models)) != len(self.fallback_models):
            raise ValueError("Fallback models must be unique")


CHAT_POLICY = CallPolicy(
    timeout_s=60,
    max_attempts=2,
    base_delay_s=0.5,
    max_delay_s=2,
    fallback_models=("gemma4:e4b",),
)

# Allow more time for long invoices and retry transient failures without switching extraction models.
INVOICE_POLICY = CallPolicy(
    timeout_s=180,
    max_attempts=3,
    base_delay_s=2,
    max_delay_s=10,
)

JUDGE_POLICY = CallPolicy(
    timeout_s=300,
    max_attempts=4,
    base_delay_s=2,
    max_delay_s=30,
)


def backoff_delay(attempt: int, policy: CallPolicy, rng) -> float:
    """Attempt 0 is the first failed call on the current model."""
    if attempt < 0:
        raise ValueError("attempt cannot be negative")

    limit = policy.base_delay_s
    for _ in range(attempt):
        if limit == 0 or limit >= policy.max_delay_s:
            break
        limit = min(limit * 2, policy.max_delay_s)

    return rng.uniform(0, limit)


def chat(
    messages: list[dict[str, str]],
    *,
    policy: CallPolicy,
    model: str,
    base_url: str,
    num_ctx: int,
    format: str | dict | None = None,
    sleep=time.sleep,
    rng=random,
) -> ollama.OllamaResponse:
    """Try the main model, then each fallback in order.

    Retry transport failures and HTTP 5xx up to max_attempts per model.
    Move to the next model immediately on HTTP 404 or after the last attempt.

    Raises:
        ValueError: If the main model is also a fallback.
        httpx.HTTPStatusError: HTTP 404 on the last model, or any other HTTP 4xx.
        ollama.OllamaResponseError: An unreliable response stops all attempts.
        ollama.OllamaUnavailable: The last model exhausted its retries.
    """
    if model in policy.fallback_models:
        raise ValueError("The main model cannot also be a fallback")

    models = [model]
    models.extend(policy.fallback_models)
    last_error = None

    for current_model in models:
        if current_model != model:
            logger.warning("Switching to fallback model %s", current_model)

        for attempt in range(policy.max_attempts):
            try:
                return ollama.chat(
                    messages,
                    model=current_model,
                    base_url=base_url,
                    num_ctx=num_ctx,
                    format=format,
                    timeout=policy.timeout_s,
                )
            except httpx.HTTPStatusError as error:
                if error.response.status_code != 404:
                    raise
                logger.error("Ollama returned 404 for model %s", current_model)
                if current_model == models[-1]:
                    raise
                break
            except ollama.OllamaUnavailable as error:
                last_error = error
                if attempt + 1 == policy.max_attempts:
                    break

                delay = backoff_delay(attempt, policy, rng)
                logger.warning(
                    "Model %s failed on attempt %d/%d. Retrying in %.2f seconds",
                    current_model, attempt + 1, policy.max_attempts, delay,
                )
                sleep(delay)

    logger.error("All configured models failed: %s", models)
    assert last_error is not None  # at least one attempt ran and every 404 on the last model raised directly
    raise last_error
