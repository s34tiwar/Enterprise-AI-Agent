import asyncio
import json
import time

from app.core.config import Settings
from app.models.agentic import (
    PlannedTool,
    QueryPlan,
    RankedDocumentCandidate,
    RetrievalRoute,
    Subquery,
    TraceStatus,
)
from app.models.crm import UserRole
from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext
from app.services.agent_executor import AgenticPlanExecutor
from app.services.crm_agent import ToolExecutionResult
from app.services.hybrid_search import HybridSearchOutcome


def search_result(label: str) -> SemanticSearchResult:
    return SemanticSearchResult(
        score=0.9,
        chunk_id=f"chunk-{label}",
        source_document_id=f"DOC-{label}",
        source_title=label,
        source_uri=f"kb://{label}",
        content=f"policy {label}",
        tenant_id="TENANT-001",
        version="1.0",
        chunk_index=0,
    )


class FakeHybrid:
    def __init__(self, delay: float = 0, fail_query: str | None = None) -> None:
        self.delay = delay
        self.fail_query = fail_query
        self.contexts: list[VerifiedRetrievalContext] = []

    def search(self, query: str, *, context: VerifiedRetrievalContext) -> HybridSearchOutcome:
        time.sleep(self.delay)
        self.contexts.append(context)
        if query == self.fail_query:
            raise RuntimeError("synthetic failure containing secret text")
        result = search_result(query)
        return HybridSearchOutcome(
            candidates=[RankedDocumentCandidate(result=result, rrf_score=0.1)],
            semantic_results=[result],
            keyword_results=[],
            duration_ms=self.delay * 1000,
        )


class FakeCRM:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def execute(self, **kwargs: object) -> ToolExecutionResult:
        self.calls.append(kwargs)
        claim_id = str(kwargs["arguments"]["claim_id"])  # type: ignore[index]
        return ToolExecutionResult(
            content=json.dumps({"claim_id": claim_id, "status": "pending_information"}),
            evidence_ids=[claim_id],
            duration_ms=1,
        )


def verified() -> VerifiedRetrievalContext:
    return VerifiedRetrievalContext(
        tenant_id="TENANT-001", roles=[UserRole.CLAIMS_MANAGER]
    )


def executor(hybrid: FakeHybrid, crm: FakeCRM | None = None) -> AgenticPlanExecutor:
    return AgenticPlanExecutor(
        crm=crm or FakeCRM(),  # type: ignore[arg-type]
        hybrid=hybrid,  # type: ignore[arg-type]
        settings=Settings(
            _env_file=None,
            reranker_enabled=False,
            agent_total_deadline_seconds=2,
        ),
    )


def test_executor_runs_independent_searches_concurrently() -> None:
    plan = QueryPlan(
        route=RetrievalRoute.KNOWLEDGE_ONLY,
        subqueries=[
            Subquery(subquery_id="q1", query="first", tool="search_knowledge"),
            Subquery(subquery_id="q2", query="second", tool="search_knowledge"),
        ],
    )
    started = time.perf_counter()
    outcome = asyncio.run(executor(FakeHybrid(delay=0.08)).execute(plan, context=verified()))
    elapsed = time.perf_counter() - started

    assert elapsed < 0.14
    assert len(outcome.evidence) == 2
    assert outcome.partial_failure is False


def test_executor_orders_dependencies_and_preserves_verified_identity() -> None:
    crm = FakeCRM()
    hybrid = FakeHybrid()
    plan = QueryPlan(
        route=RetrievalRoute.COMBINED,
        subqueries=[
            Subquery(
                subquery_id="q1",
                query="claim",
                tool="get_claim",
                arguments={
                    "claim_id": "CLM-1001",
                    "tenant_id": "ATTACKER",
                    "role": "compliance_officer",
                },
            ),
            Subquery(
                subquery_id="q2",
                query="procedure",
                tool="search_knowledge",
                depends_on=["q1"],
            ),
        ],
    )

    outcome = asyncio.run(executor(hybrid, crm).execute(plan, context=verified()))

    assert [event.subquery_id for event in outcome.trace] == ["q1", "q2"]
    assert crm.calls[0]["tenant_id"] == "TENANT-001"
    assert crm.calls[0]["role"] is UserRole.CLAIMS_MANAGER
    assert crm.calls[0]["arguments"] == {"claim_id": "CLM-1001"}
    assert hybrid.contexts[0] == verified()


def test_executor_handles_partial_failure_without_leaking_error_content() -> None:
    plan = QueryPlan(
        route=RetrievalRoute.KNOWLEDGE_ONLY,
        subqueries=[
            Subquery(subquery_id="q1", query="works", tool="search_knowledge"),
            Subquery(subquery_id="q2", query="fails", tool="search_knowledge"),
        ],
    )
    outcome = asyncio.run(
        executor(FakeHybrid(fail_query="fails")).execute(plan, context=verified())
    )

    assert outcome.partial_failure is True
    assert len(outcome.evidence) == 1
    failed = next(event for event in outcome.trace if event.status is TraceStatus.FAILED)
    assert failed.error_type == "RuntimeError"
    assert "secret" not in failed.model_dump_json()
