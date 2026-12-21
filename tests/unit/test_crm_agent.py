import json
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.models.crm import UserRole
from app.repositories.crm import CRMRepository
from app.services.crm_agent import (
    CRM_TOOLS,
    CRMToolAgent,
    CRMToolExecutor,
    GET_CLAIM_TOOL,
)
from app.services.ollama_client import LLMMaxStepsError


def test_executor_returns_only_authorized_claim() -> None:
    executor = CRMToolExecutor(CRMRepository())

    result = executor.execute(
        tool_name="get_claim",
        arguments={"claim_id": "CLM-1001"},
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )

    assert json.loads(result.content)["claim_id"] == "CLM-1001"
    assert result.evidence_ids == ["CLM-1001"]
    assert result.duration_ms >= 0


def test_executor_hides_cross_tenant_and_unauthorized_claims() -> None:
    executor = CRMToolExecutor(CRMRepository())

    cross_tenant = executor.execute(
        tool_name="get_claim",
        arguments={"claim_id": "CLM-2002"},
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )
    unauthorized = executor.execute(
        tool_name="get_claim",
        arguments={"claim_id": "CLM-1001"},
        tenant_id="TENANT-001",
        role=UserRole.CUSTOMER_SERVICE,
    )

    expected = {"error": "Record not found or not authorized"}
    assert json.loads(cross_tenant.content) == expected
    assert json.loads(unauthorized.content) == expected
    assert cross_tenant.evidence_ids == []
    assert unauthorized.evidence_ids == []


def test_executor_retrieves_authorized_customer_and_case() -> None:
    executor = CRMToolExecutor(CRMRepository())

    customer = executor.execute(
        tool_name="get_customer",
        arguments={"customer_id": "CUST-1001"},
        tenant_id="TENANT-001",
        role=UserRole.CUSTOMER_SERVICE,
    )
    case = executor.execute(
        tool_name="get_case",
        arguments={"case_id": "CASE-1001"},
        tenant_id="TENANT-001",
        role=UserRole.CUSTOMER_SERVICE,
    )

    assert json.loads(customer.content)["customer_id"] == "CUST-1001"
    assert customer.evidence_ids == ["CUST-1001"]
    assert json.loads(case.content)["case_id"] == "CASE-1001"
    assert case.evidence_ids == ["CASE-1001"]


def test_executor_rejects_unknown_tools_and_invalid_arguments() -> None:
    executor = CRMToolExecutor(CRMRepository())

    unknown = executor.execute(
        tool_name="delete_claim",
        arguments={"claim_id": "CLM-1001"},
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )
    invalid = executor.execute(
        tool_name="get_claim",
        arguments={"claim_id": "not-a-claim"},
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )

    assert json.loads(unknown.content) == {"error": "Tool is not allowed"}
    assert json.loads(invalid.content) == {"error": "Invalid tool arguments"}


class FakeToolClient:
    def __init__(self) -> None:
        self.requests: list[dict[str, object]] = []

    def chat(self, **kwargs: object) -> SimpleNamespace:
        self.requests.append(kwargs)
        if len(self.requests) == 1:
            tool_call = SimpleNamespace(
                function=SimpleNamespace(
                    name="get_claim",
                    arguments={"claim_id": "CLM-1001"},
                )
            )
            message = SimpleNamespace(content="", tool_calls=[tool_call])
        else:
            message = SimpleNamespace(
                content="The physician statement is missing.",
                tool_calls=None,
            )
        return SimpleNamespace(
            message=message,
            prompt_eval_count=20,
            eval_count=5,
            total_duration=500_000_000,
        )


def test_agent_calls_tool_then_returns_grounded_answer() -> None:
    client = FakeToolClient()
    agent = CRMToolAgent(
        client=client,
        repository=CRMRepository(),
        settings=Settings(_env_file=None),
    )

    result = agent.answer(
        question="Why was CLM-1001 delayed?",
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )

    assert result.answer == "The physician statement is missing."
    assert result.tool_names == ["get_claim"]
    assert result.evidence_ids == ["CLM-1001"]
    assert result.metrics.model_calls == 2
    assert result.metrics.input_tokens == 40
    assert result.metrics.output_tokens == 10
    assert result.metrics.total_tokens == 50
    assert result.metrics.server_duration_ms == 1000
    assert result.metrics.tool_duration_ms >= 0
    assert result.metrics.estimated_api_cost_usd == 0
    assert len(client.requests) == 2
    assert client.requests[0]["tools"] == CRM_TOOLS
    tool_message = next(
        message
        for message in client.requests[1]["messages"]
        if isinstance(message, dict) and message.get("role") == "tool"
    )
    assert json.loads(tool_message["content"])["claim_id"] == "CLM-1001"
    assert "tenant_id" not in GET_CLAIM_TOOL["function"]["parameters"]["properties"]
    assert "role" not in GET_CLAIM_TOOL["function"]["parameters"]["properties"]


class AlwaysCallsToolClient:
    def chat(self, **kwargs: object) -> SimpleNamespace:
        tool_call = SimpleNamespace(
            function=SimpleNamespace(
                name="get_claim",
                arguments={"claim_id": "CLM-1001"},
            )
        )
        return SimpleNamespace(
            message=SimpleNamespace(content="", tool_calls=[tool_call]),
            prompt_eval_count=10,
            eval_count=2,
            total_duration=10_000_000,
        )


def test_agent_stops_after_configured_maximum_steps() -> None:
    agent = CRMToolAgent(
        client=AlwaysCallsToolClient(),
        repository=CRMRepository(),
        settings=Settings(_env_file=None, llm_max_tool_steps=2),
    )

    with pytest.raises(LLMMaxStepsError, match="maximum of 2"):
        agent.answer(
            question="Keep looking up this claim.",
            tenant_id="TENANT-001",
            role=UserRole.CLAIMS_MANAGER,
        )
