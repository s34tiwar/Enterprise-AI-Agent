import json
import time
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.models.llm import LLMResponse, StructuredLLMResponse
from app.services.llm_metrics import build_ollama_metrics
from app.services.ollama_client import (
    LLMInvalidResponseError,
    OllamaChatClient,
    create_ollama_client,
)


StructuredOutput = TypeVar("StructuredOutput", bound=BaseModel)


class OllamaLLMService:
    """Small provider adapter for local Ollama chat completions."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: OllamaChatClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        if self.settings.llm_provider != "ollama":
            raise ValueError("OllamaLLMService requires LLM_PROVIDER=ollama")
        if client is None:
            client = create_ollama_client(self.settings)
        self.client = client

    def generate(self, *, system_prompt: str, user_prompt: str) -> LLMResponse:
        started_at = time.perf_counter()
        response = self.client.chat(
            model=self.settings.ollama_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=False,
            keep_alive=self.settings.ollama_keep_alive,
            think=False,
            options={
                "temperature": self.settings.llm_temperature,
                "num_ctx": self.settings.llm_context_window,
                "num_predict": self.settings.llm_max_output_tokens,
            },
        )

        return LLMResponse(
            text=response.message.content or "",
            metrics=build_ollama_metrics(
                [response],
                fallback_model=self.settings.ollama_model,
                response_latency_ms=(time.perf_counter() - started_at) * 1000,
            ),
        )

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[StructuredOutput],
    ) -> StructuredLLMResponse[StructuredOutput]:
        """Generate JSON constrained by a schema, then validate it with Pydantic."""
        started_at = time.perf_counter()
        schema = response_model.model_json_schema()
        schema_instruction = (
            "Return only JSON that matches this schema:\n"
            f"{json.dumps(schema, separators=(',', ':'))}"
        )
        response = self.client.chat(
            model=self.settings.ollama_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"{user_prompt}\n\n{schema_instruction}"},
            ],
            format=schema,
            keep_alive=self.settings.ollama_keep_alive,
            stream=False,
            think=False,
            options={
                "temperature": 0,
                "num_ctx": self.settings.llm_context_window,
                "num_predict": self.settings.llm_max_output_tokens,
            },
        )
        metrics = build_ollama_metrics(
            [response], fallback_model=self.settings.ollama_model,
            response_latency_ms=(time.perf_counter() - started_at) * 1000,
        )
        try:
            data = response_model.model_validate_json(response.message.content or "")
        except ValidationError as error:
            raise LLMInvalidResponseError(
                "Model returned a response that did not match the required schema"
            ) from error

        return StructuredLLMResponse[response_model](
            data=data,
            metrics=metrics,
        )
