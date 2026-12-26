"""Retrieval quality metrics, latency summaries, and failure analysis."""

import json
from app.evaluation.metrics import percentile, recall_at_k
from pathlib import Path
from statistics import median

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models.crm import UserRole
from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext


class RetrievalEvaluationModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RetrievalCase(RetrievalEvaluationModel):
    case_id: str
    question: str
    tenant_id: str
    roles: list[UserRole]
    relevant_document_ids: list[str] = Field(min_length=1)

    @property
    def context(self) -> VerifiedRetrievalContext:
        return VerifiedRetrievalContext(tenant_id=self.tenant_id, roles=self.roles)


class RetrievalCaseResult(RetrievalEvaluationModel):
    case_id: str
    retrieved_chunk_ids: list[str]
    retrieved_document_ids: list[str]
    relevant_document_ids: list[str]
    precision_at_k: float = Field(ge=0, le=1)
    recall_at_k: float = Field(ge=0, le=1)
    latency_ms: float = Field(ge=0)


class RetrievalEvaluationReport(RetrievalEvaluationModel):
    backend: str
    top_k: int
    results: list[RetrievalCaseResult]

    @computed_field
    @property
    def mean_precision_at_k(self) -> float:
        if not self.results:
            return 0
        return sum(result.precision_at_k for result in self.results) / len(self.results)

    @computed_field
    @property
    def mean_recall_at_k(self) -> float:
        if not self.results:
            return 0
        return sum(result.recall_at_k for result in self.results) / len(self.results)

    @computed_field
    @property
    def p50_latency_ms(self) -> float:
        return median(result.latency_ms for result in self.results) if self.results else 0

    @computed_field
    @property
    def p95_latency_ms(self) -> float:
        if not self.results:
            return 0
        return percentile([result.latency_ms for result in self.results], 0.95)

    @computed_field
    @property
    def failed_case_ids(self) -> list[str]:
        return [
            result.case_id for result in self.results if result.recall_at_k < 1
        ]


def load_retrieval_cases(path: Path) -> list[RetrievalCase]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [RetrievalCase.model_validate(case) for case in payload]


def score_retrieval_case(
    case: RetrievalCase,
    results: list[SemanticSearchResult],
    *,
    top_k: int,
    latency_ms: float,
) -> RetrievalCaseResult:
    retrieved = results[:top_k]
    relevant = set(case.relevant_document_ids)
    retrieved_documents = [result.source_document_id for result in retrieved]
    relevant_chunks = sum(
        document_id in relevant for document_id in retrieved_documents
    )
    return RetrievalCaseResult(
        case_id=case.case_id,
        retrieved_chunk_ids=[result.chunk_id for result in retrieved],
        retrieved_document_ids=retrieved_documents,
        relevant_document_ids=case.relevant_document_ids,
        precision_at_k=(relevant_chunks / len(retrieved) if retrieved else 0),
        recall_at_k=recall_at_k(retrieved_documents, relevant, top_k),
        latency_ms=latency_ms,
    )
