from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.models.llm import ClaimAnswer
from app.services.llm import OllamaLLMService
from app.services.ollama_client import LLMInvalidResponseError


class FakeOllamaClient:
    def __init__(self, content: str = "The physician statement is missing.") -> None:
        self.request: dict[str, object] | None = None
        self.content = content

    def chat(self, **kwargs: object) -> SimpleNamespace:
        self.request = kwargs
        return SimpleNamespace(
            message=SimpleNamespace(content=self.content),
            model="qwen3.5:2b",
            prompt_eval_count=42,
            eval_count=9,
            total_duration=1_250_000_000,
            load_duration=100_000_000,
        )


def test_generate_returns_text_and_usage_metrics() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        ollama_model="qwen3.5:2b",
        llm_temperature=0.2,
        llm_context_window=4096,
        llm_max_output_tokens=100,
    )
    client = FakeOllamaClient()
    service = OllamaLLMService(settings=settings, client=client)

    result = service.generate(
        system_prompt="Use only the evidence.",
        user_prompt="Why was the claim delayed?",
    )

    assert result.text == "The physician statement is missing."
    assert result.metrics.provider == "ollama"
    assert result.metrics.model == "qwen3.5:2b"
    assert result.metrics.model_calls == 1
    assert result.metrics.input_tokens == 42
    assert result.metrics.output_tokens == 9
    assert result.metrics.total_tokens == 51
    assert result.metrics.server_duration_ms == 1250
    assert result.metrics.load_duration_ms == 100
    assert result.metrics.response_latency_ms >= 0
    assert result.metrics.estimated_api_cost_usd == 0
    assert client.request is not None
    assert client.request["think"] is False
    assert client.request["options"] == {
        "temperature": 0.2,
        "num_ctx": 4096,
        "num_predict": 100,
    }


def test_generate_structured_validates_claim_answer() -> None:
    content = """{
        "answer": "The physician statement is missing.",
        "delay_reason": "Attending physician statement not received.",
        "next_steps": ["Send a reminder."],
        "evidence_ids": ["CLM-1001", "DOC-1001"],
        "insufficient_evidence": false
    }"""
    client = FakeOllamaClient(content)
    service = OllamaLLMService(
        settings=Settings(_env_file=None, llm_max_output_tokens=200),
        client=client,
    )

    result = service.generate_structured(
        system_prompt="Use only supplied evidence.",
        user_prompt="Why was this claim delayed?",
        response_model=ClaimAnswer,
    )

    assert result.data.delay_reason == "Attending physician statement not received."
    assert result.data.evidence_ids == ["CLM-1001", "DOC-1001"]
    assert result.metrics.input_tokens == 42
    assert client.request is not None
    assert client.request["format"] == ClaimAnswer.model_json_schema()
    assert client.request["options"] == {
        "temperature": 0,
        "num_ctx": 4096,
        "num_predict": 200,
    }


def test_generate_structured_rejects_unvalidated_output() -> None:
    client = FakeOllamaClient(
        '{"answer":"Unsupported","delay_reason":null,'
        '"next_steps":[],"evidence_ids":[],"insufficient_evidence":false}'
    )
    service = OllamaLLMService(settings=Settings(_env_file=None), client=client)

    with pytest.raises(LLMInvalidResponseError, match="required schema"):
        service.generate_structured(
            system_prompt="Use evidence.",
            user_prompt="Answer the question.",
            response_model=ClaimAnswer,
        )
