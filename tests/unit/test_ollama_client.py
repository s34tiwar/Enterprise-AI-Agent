from collections.abc import Sequence
from typing import Any

import httpx
import pytest
from ollama import ResponseError

from app.services.ollama_client import (
    LLMRateLimitError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
    ReliableOllamaClient,
)


class SequenceClient:
    def __init__(self, outcomes: Sequence[Any]) -> None:
        self.outcomes = list(outcomes)
        self.call_count = 0

    def chat(self, **kwargs: Any) -> Any:
        outcome = self.outcomes[self.call_count]
        self.call_count += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def reliable_client(
    outcomes: Sequence[Any],
    delays: list[float],
    *,
    max_retries: int = 2,
) -> tuple[ReliableOllamaClient, SequenceClient]:
    client = SequenceClient(outcomes)
    wrapper = ReliableOllamaClient(
        client,
        max_retries=max_retries,
        base_delay_seconds=0.1,
        sleep=delays.append,
    )
    return wrapper, client


def test_transient_failures_retry_with_exponential_backoff() -> None:
    delays: list[float] = []
    wrapper, client = reliable_client(
        [ConnectionError("offline"), httpx.ReadTimeout("slow"), "success"],
        delays,
    )

    assert wrapper.chat(model="test") == "success"
    assert client.call_count == 3
    assert delays == [0.1, 0.2]


def test_timeout_is_normalized_after_retries_are_exhausted() -> None:
    delays: list[float] = []
    wrapper, client = reliable_client(
        [httpx.ReadTimeout("slow"), httpx.ReadTimeout("still slow")],
        delays,
        max_retries=1,
    )

    with pytest.raises(LLMTimeoutError, match="timed out"):
        wrapper.chat(model="test")

    assert client.call_count == 2
    assert delays == [0.1]


@pytest.mark.parametrize(
    ("status_code", "expected_error", "expected_calls"),
    [
        (429, LLMRateLimitError, 2),
        (503, LLMUnavailableError, 2),
        (400, LLMRequestError, 1),
    ],
)
def test_http_errors_are_classified(
    status_code: int,
    expected_error: type[Exception],
    expected_calls: int,
) -> None:
    delays: list[float] = []
    errors = [ResponseError("request failed", status_code)] * expected_calls
    wrapper, client = reliable_client(errors, delays, max_retries=1)

    with pytest.raises(expected_error):
        wrapper.chat(model="test")

    assert client.call_count == expected_calls
