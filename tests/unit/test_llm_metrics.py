from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services.llm_metrics import build_ollama_metrics


def test_metrics_aggregate_multiple_model_calls() -> None:
    first = SimpleNamespace(
        model="qwen3.5:2b",
        prompt_eval_count=100,
        eval_count=20,
        total_duration=1_500_000_000,
        load_duration=200_000_000,
    )
    second = SimpleNamespace(
        model="qwen3.5:2b",
        prompt_eval_count=150,
        eval_count=30,
        total_duration=2_000_000_000,
        load_duration=0,
    )

    metrics = build_ollama_metrics(
        [first, second],
        fallback_model="fallback",
        response_latency_ms=3750,
        tool_duration_ms=12.5,
    )

    assert metrics.provider == "ollama"
    assert metrics.model_calls == 2
    assert metrics.input_tokens == 250
    assert metrics.output_tokens == 50
    assert metrics.total_tokens == 300
    assert metrics.response_latency_ms == 3750
    assert metrics.server_duration_ms == 3500
    assert metrics.load_duration_ms == 200
    assert metrics.tool_duration_ms == 12.5
    assert metrics.estimated_api_cost_usd == Decimal("0")


def test_metrics_require_at_least_one_response() -> None:
    with pytest.raises(ValueError, match="at least one"):
        build_ollama_metrics(
            [],
            fallback_model="qwen3.5:2b",
            response_latency_ms=0,
        )
