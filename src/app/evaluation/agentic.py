"""Routing, decomposition, and ranked-retrieval metrics for Phase 6."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.models.agentic import PlannedTool, QueryPlan, RetrievalRoute
from app.models.crm import UserRole
from app.models.retrieval import VerifiedRetrievalContext
from app.evaluation.metrics import ranking_metrics


class AgenticEvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    question: str
    tenant_id: str
    roles: list[UserRole]
    expected_route: RetrievalRoute
    expected_tools: list[PlannedTool]
    relevant_document_ids: list[str]
    relevant_record_ids: list[str]

    @property
    def context(self) -> VerifiedRetrievalContext:
        return VerifiedRetrievalContext(tenant_id=self.tenant_id, roles=self.roles)


def load_agentic_cases(path: Path) -> list[AgenticEvaluationCase]:
    return [
        AgenticEvaluationCase.model_validate(item)
        for item in json.loads(path.read_text(encoding="utf-8"))
    ]


def routing_correct(case: AgenticEvaluationCase, plan: QueryPlan) -> bool:
    return plan.route is case.expected_route


def decomposition_coverage(case: AgenticEvaluationCase, plan: QueryPlan) -> float:
    expected = set(case.expected_tools)
    if not expected:
        return 1.0 if not plan.subqueries else 0.0
    actual = {item.tool for item in plan.subqueries}
    return len(expected & actual) / len(expected)


def ranked_metrics(
    retrieved_document_ids: list[str],
    relevant_document_ids: list[str],
    *,
    k: int,
) -> dict[str, float]:
    shared = ranking_metrics(retrieved_document_ids, relevant_document_ids, k)
    return {
        "recall_at_k": shared[f"recall_at_{k}"],
        "mrr": shared["mrr"],
        "ndcg_at_k": shared[f"ndcg_at_{k}"],
    }
