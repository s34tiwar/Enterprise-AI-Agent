"""Timeouts, retries, and stable application errors for Ollama requests."""

import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx
from ollama import Client, ResponseError

from app.core.config import Settings


class OllamaChatClient(Protocol):
    def chat(self, **kwargs: Any) -> Any: ...


class LLMError(Exception):
    """Base error exposed by the application's LLM layer."""


class LLMTimeoutError(LLMError):
    pass


class LLMUnavailableError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    pass


class LLMRequestError(LLMError):
    pass


class LLMInvalidResponseError(LLMError):
    pass


class LLMMaxStepsError(LLMError):
    pass


class ReliableOllamaClient:
    """Retries transient Ollama failures with exponential backoff."""

    def __init__(
        self,
        client: OllamaChatClient,
        *,
        max_retries: int,
        base_delay_seconds: float,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client
        self.max_retries = max_retries
        self.base_delay_seconds = base_delay_seconds
        self.sleep = sleep

    def chat(self, **kwargs: Any) -> Any:
        for attempt in range(self.max_retries + 1):
            try:
                return self.client.chat(**kwargs)
            except httpx.TimeoutException as error:
                if attempt == self.max_retries:
                    raise LLMTimeoutError("Local model request timed out") from error
            except ConnectionError as error:
                if attempt == self.max_retries:
                    raise LLMUnavailableError("Ollama is unavailable") from error
            except ResponseError as error:
                if error.status_code == 429:
                    if attempt == self.max_retries:
                        raise LLMRateLimitError("Model rate limit exceeded") from error
                elif error.status_code >= 500:
                    if attempt == self.max_retries:
                        raise LLMUnavailableError("Ollama server error") from error
                else:
                    raise LLMRequestError(
                        f"Ollama rejected the request: {error.error}"
                    ) from error

            self.sleep(self.base_delay_seconds * (2**attempt))

        raise AssertionError("retry loop ended unexpectedly")


def create_ollama_client(settings: Settings) -> ReliableOllamaClient:
    client = Client(
        host=settings.ollama_base_url,
        timeout=settings.llm_timeout_seconds,
    )
    return ReliableOllamaClient(
        client,
        max_retries=settings.llm_max_retries,
        base_delay_seconds=settings.llm_retry_base_delay_seconds,
    )
