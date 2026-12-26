"""Build consistent usage, cost, and latency metrics for LLM calls."""

from decimal import Decimal
from app.core.performance import record
from typing import Any

from app.models.llm import LLMMetrics


OLLAMA_API_COST_USD = Decimal("0")


def build_ollama_metrics(
    responses: list[Any],
    *,
    fallback_model: str,
    response_latency_ms: float,
    tool_duration_ms: float = 0,
) -> LLMMetrics:
    """Aggregate one or more Ollama responses from a logical request."""
    if not responses:
        raise ValueError("at least one model response is required")

    for response in responses:
        for field, stage in (("load_duration", "ollama_load"), ("prompt_eval_duration", "ollama_prompt"),
                             ("eval_duration", "ollama_decode"), ("total_duration", "ollama_total")):
            value = getattr(response, field, None)
            if value is not None:
                record(stage, value / 1_000_000)
    model = next(
        (
            response.model
            for response in reversed(responses)
            if getattr(response, "model", None)
        ),
        fallback_model,
    )
    return LLMMetrics(
        provider="ollama",
        model=model,
        model_calls=len(responses),
        input_tokens=sum(
            getattr(response, "prompt_eval_count", None) or 0
            for response in responses
        ),
        output_tokens=sum(
            getattr(response, "eval_count", None) or 0 for response in responses
        ),
        response_latency_ms=response_latency_ms,
        server_duration_ms=sum(
            (getattr(response, "total_duration", None) or 0) / 1_000_000
            for response in responses
        ),
        load_duration_ms=sum(
            (getattr(response, "load_duration", None) or 0) / 1_000_000
            for response in responses
        ),
        tool_duration_ms=tool_duration_ms,
        estimated_api_cost_usd=OLLAMA_API_COST_USD,
    )
