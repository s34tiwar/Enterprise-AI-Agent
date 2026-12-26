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
    SEARCH_KNOWLEDGE_TOOL,
)
from app.models.retrieval import SemanticSearchResult
from app.services.rag_retrieval import RetrievalOutcome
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

    assert json.loads(cross_tenant.content) == {"error": "Record not found or not authorized"}
    assert json.loads(unauthorized.content) == {"error": "Tool is not allowed or authorized"}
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

    assert json.loads(unknown.content) == {"error": "Tool is not allowed or authorized"}
    assert json.loads(invalid.content) == {"error": "Invalid tool arguments"}


class FakeKnowledgeRetriever:
    def __init__(self) -> None:
        self.context = None

    def retrieve(self, question: str, *, context: object, top_k: int) -> RetrievalOutcome:
        self.context = context
        return RetrievalOutcome(
            results=[
                SemanticSearchResult(
                    score=0.9,
                    chunk_id="chunk-policy",
                    source_document_id="DOC-1001",
                    source_title="Claims Procedure",
                    source_uri="kb://tenant-001/claims",
                    content="Send a reminder within three business days.",
                    tenant_id="TENANT-001",
                    version="1",
                    chunk_index=0,
                )
            ][:top_k],
            duration_ms=1,
        )


def test_executor_searches_knowledge_with_verified_identity() -> None:
    retriever = FakeKnowledgeRetriever()
    executor = CRMToolExecutor(CRMRepository(), retriever)  # type: ignore[arg-type]

    result = executor.execute(
        tool_name="search_knowledge",
        arguments={"query": "What is the reminder procedure?", "top_k": 2},
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )

    assert result.evidence_ids == ["chunk-policy"]
    assert json.loads(result.content)["evidence"][0]["document_id"] == "DOC-1001"
    assert getattr(retriever.context, "tenant_id") == "TENANT-001"
    assert SEARCH_KNOWLEDGE_TOOL in CRM_TOOLS
    properties = SEARCH_KNOWLEDGE_TOOL["function"]["parameters"]["properties"]
    assert "tenant_id" not in properties
    assert "role" not in properties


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


class CRMAndKnowledgeClient:
    def __init__(self) -> None:
        self.calls = 0

    def chat(self, **kwargs: object) -> SimpleNamespace:
        self.calls += 1
        if self.calls == 1:
            tool_calls = [
                SimpleNamespace(
                    function=SimpleNamespace(
                        name="get_claim",
                        arguments={"claim_id": "CLM-1001"},
                    )
                ),
                SimpleNamespace(
                    function=SimpleNamespace(
                        name="search_knowledge",
                        arguments={"query": "missing physician statement"},
                    )
                ),
            ]
            message = SimpleNamespace(content="", tool_calls=tool_calls)
        else:
            message = SimpleNamespace(
                content="The claim and procedure both indicate missing information.",
                tool_calls=None,
            )
        return SimpleNamespace(
            message=message,
            prompt_eval_count=10,
            eval_count=5,
            total_duration=1_000_000,
        )


def test_agent_supports_question_requiring_crm_and_policy_evidence() -> None:
    agent = CRMToolAgent(
        client=CRMAndKnowledgeClient(),
        repository=CRMRepository(),
        knowledge_retriever=FakeKnowledgeRetriever(),  # type: ignore[arg-type]
        settings=Settings(_env_file=None),
    )

    result = agent.answer(
        question="Why is CLM-1001 delayed and what is the procedure?",
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )

    assert result.tool_names == ["get_claim", "search_knowledge"]
    assert result.evidence_ids == ["CLM-1001", "chunk-policy"]
    assert result.metrics.model_calls == 2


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
