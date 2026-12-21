from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.routes.agent import get_crm_agent
from app.main import app
from app.models.llm import LLMMetrics, ToolAgentResponse
from app.services.ollama_client import (
    LLMInvalidResponseError,
    LLMMaxStepsError,
    LLMRateLimitError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
)

client = TestClient(app)


def metrics() -> LLMMetrics:
    return LLMMetrics(
        provider="ollama",
        model="test-model",
        model_calls=2,
        input_tokens=20,
        output_tokens=5,
        response_latency_ms=25,
        server_duration_ms=20,
        load_duration_ms=1,
        tool_duration_ms=2,
        estimated_api_cost_usd=Decimal("0"),
    )


class SuccessfulAgent:
    def answer(self, *, question: str, tenant_id: str, role: object) -> ToolAgentResponse:
        assert question == "Why was CLM-1001 delayed?"
        assert tenant_id == "TENANT-001"
        assert str(role) == "claims_manager"
        return ToolAgentResponse(
            answer="The physician statement is missing.",
            tool_names=["get_claim"],
            evidence_ids=["CLM-1001"],
            metrics=metrics(),
        )


def test_agent_endpoint_uses_header_identity() -> None:
    app.dependency_overrides[get_crm_agent] = lambda: SuccessfulAgent()
    try:
        response = client.post(
            "/api/v1/agent/query",
            headers={
                "X-Tenant-ID": "TENANT-001",
                "X-User-Role": "claims_manager",
            },
            json={"question": "Why was CLM-1001 delayed?"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["evidence_ids"] == ["CLM-1001"]
    assert response.json()["metrics"]["tool_duration_ms"] == 2


def test_agent_endpoint_requires_identity_headers() -> None:
    response = client.post(
        "/api/v1/agent/query",
        json={"question": "Why was CLM-1001 delayed?"},
    )

    assert response.status_code == 422


class FailingAgent:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def answer(self, **kwargs: object) -> ToolAgentResponse:
        raise self.error


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_detail"),
    [
        (LLMTimeoutError("secret"), 504, "The model request timed out"),
        (LLMRateLimitError("secret"), 429, "The model is temporarily busy"),
        (LLMUnavailableError("secret"), 503, "The model service is unavailable"),
        (LLMRequestError("secret"), 502, "The model could not complete the request"),
        (LLMInvalidResponseError("secret"), 502, "The model could not complete the request"),
        (LLMMaxStepsError("secret"), 502, "The model could not complete the request"),
    ],
)
def test_agent_endpoint_returns_safe_errors(
    error: Exception,
    expected_status: int,
    expected_detail: str,
) -> None:
    app.dependency_overrides[get_crm_agent] = lambda: FailingAgent(error)
    try:
        response = client.post(
            "/api/v1/agent/query",
            headers={
                "X-Tenant-ID": "TENANT-001",
                "X-User-Role": "claims_manager",
            },
            json={"question": "Why was CLM-1001 delayed?"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == expected_status
    assert response.json() == {"detail": expected_detail}
    assert "secret" not in response.text
