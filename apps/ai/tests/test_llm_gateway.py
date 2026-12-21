import pytest

from app.llm_gateway import CallPolicy, backoff_delay


class UpperBound:
    """Fake rng whose uniform() returns the upper limit, so delays are deterministic."""

    def uniform(self, low: float, high: float) -> float:
        return high


def policy(**overrides) -> CallPolicy:
    values = {"timeout_s": 10, "max_attempts": 3, "base_delay_s": 0.5, "max_delay_s": 4}
    return CallPolicy(**(values | overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        {"max_attempts": 0},
        {"timeout_s": 0},
        {"timeout_s": -1},
        {"base_delay_s": -0.1},
        {"max_delay_s": -1, "base_delay_s": -2},
        {"base_delay_s": 5},
        {"fallback_models": ("small", "small")},
    ],
)
def test_invalid_policy_is_rejected(overrides):
    with pytest.raises(ValueError):
        policy(**overrides)


def test_shipped_policies_are_valid():
    from app.llm_gateway import CHAT_POLICY, JUDGE_POLICY

    assert CHAT_POLICY.fallback_models
    assert JUDGE_POLICY.fallback_models == ()


@pytest.mark.parametrize(("attempt", "expected"), [(0, 0.5), (1, 1.0), (2, 2.0), (3, 4.0), (4, 4.0)])
def test_delay_doubles_from_base_and_is_capped(attempt, expected):
    assert backoff_delay(attempt, policy(), UpperBound()) == expected


def test_jitter_draws_between_zero_and_the_limit():
    calls = []

    class Recorder:
        def uniform(self, low, high):
            calls.append((low, high))
            return low

    assert backoff_delay(2, policy(), Recorder()) == 0
    assert calls == [(0, 2.0)]


def test_huge_attempt_does_not_overflow():
    assert backoff_delay(10_000, policy(), UpperBound()) == 4.0


def test_zero_base_delay_means_no_wait():
    assert backoff_delay(5, policy(base_delay_s=0, max_delay_s=0), UpperBound()) == 0


def test_negative_attempt_is_rejected():
    with pytest.raises(ValueError):
        backoff_delay(-1, policy(), UpperBound())


# --- chat(): retries, fallback and error routing, with a fake ollama.chat ---

import httpx

from app import llm_gateway, ollama
from app.llm_gateway import chat

OK = ollama.OllamaResponse(content="ok", prompt_tokens=1, eval_count=1, duration_s=0.1)


def http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://ollama/api/chat")
    return httpx.HTTPStatusError("error", request=request, response=httpx.Response(status, request=request))


class FakeOllama:
    """Replays scripted outcomes per model: an exception is raised, anything else is returned."""

    def __init__(self, script: dict[str, list]):
        self.script = {model: list(outcomes) for model, outcomes in script.items()}
        self.calls: list[tuple[str, float]] = []

    def __call__(self, messages, *, model, base_url, num_ctx, format=None, timeout):
        self.calls.append((model, timeout))
        outcome = self.script[model].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def run(monkeypatch, script, call_policy):
    fake = FakeOllama(script)
    sleeps: list[float] = []
    monkeypatch.setattr(llm_gateway.ollama, "chat", fake)
    try:
        result = chat(
            [{"role": "user", "content": "hi"}], policy=call_policy, model="main",
            base_url="http://ollama", num_ctx=4096, sleep=sleeps.append, rng=UpperBound(),
        )
    except Exception as error:
        result = error
    return result, fake.calls, sleeps


def down() -> ollama.OllamaUnavailable:
    return ollama.OllamaUnavailable("HTTP 503")


def test_first_success_does_not_sleep(monkeypatch):
    result, calls, sleeps = run(monkeypatch, {"main": [OK]}, policy())
    assert result is OK
    assert calls == [("main", 10)]
    assert sleeps == []


def test_transient_failure_is_retried_on_the_same_model(monkeypatch):
    result, calls, sleeps = run(monkeypatch, {"main": [down(), OK]}, policy())
    assert result is OK
    assert [model for model, _ in calls] == ["main", "main"]
    assert sleeps == [0.5]


def test_retries_follow_backoff_and_skip_sleep_after_last_attempt(monkeypatch):
    script = {"main": [down(), down(), down()], "small": [OK]}
    result, calls, sleeps = run(monkeypatch, script, policy(fallback_models=("small",)))
    assert result is OK
    assert [model for model, _ in calls] == ["main", "main", "main", "small"]
    assert sleeps == [0.5, 1.0]


def test_all_models_failing_reraises_the_last_error_unwrapped(monkeypatch):
    last = down()
    script = {"main": [down(), down()], "small": [down(), last]}
    result, calls, sleeps = run(monkeypatch, script, policy(max_attempts=2, fallback_models=("small",)))
    assert result is last
    assert len(calls) == 4
    assert sleeps == [0.5, 0.5]


def test_missing_last_model_raises_the_original_404(monkeypatch):
    missing = http_error(404)
    result, calls, sleeps = run(monkeypatch, {"main": [down(), missing]}, policy(max_attempts=2))
    assert result is missing
    assert len(calls) == 2


def test_missing_model_switches_to_fallback_without_retry(monkeypatch):
    script = {"main": [http_error(404)], "small": [OK]}
    result, calls, sleeps = run(monkeypatch, script, policy(fallback_models=("small",)))
    assert result is OK
    assert [model for model, _ in calls] == ["main", "small"]
    assert sleeps == []


@pytest.mark.parametrize("status", [400, 401, 422])
def test_other_client_errors_propagate_immediately(monkeypatch, status):
    script = {"main": [http_error(status)], "small": [OK]}
    result, calls, sleeps = run(monkeypatch, script, policy(fallback_models=("small",)))
    assert isinstance(result, httpx.HTTPStatusError)
    assert result.response.status_code == status
    assert len(calls) == 1
    assert sleeps == []


def test_untrusted_response_is_neither_retried_nor_sent_to_fallback(monkeypatch):
    error = ollama.OllamaResponseError("did not finish")
    result, calls, sleeps = run(monkeypatch, {"main": [error], "small": [OK]}, policy(fallback_models=("small",)))
    assert result is error
    assert len(calls) == 1
    assert sleeps == []


def test_main_model_listed_as_fallback_is_rejected_before_any_call(monkeypatch):
    result, calls, _ = run(monkeypatch, {"main": [OK]}, policy(fallback_models=("main",)))
    assert isinstance(result, ValueError)
    assert calls == []


def test_policy_timeout_is_passed_to_every_call(monkeypatch):
    script = {"main": [down(), OK]}
    _, calls, _ = run(monkeypatch, script, policy(timeout_s=42))
    assert [timeout for _, timeout in calls] == [42, 42]
