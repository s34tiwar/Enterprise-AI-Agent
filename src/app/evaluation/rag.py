"""Deterministic RAG evaluation; no LLM judge is required."""

import json
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models.crm import UserRole
from app.models.agentic import AgenticAnswer
from app.models.rag import RAGAnswer
from app.models.retrieval import VerifiedRetrievalContext


class RAGCaseCategory(StrEnum):
    ANSWERABLE = "answerable"
    UNANSWERABLE = "unanswerable"
    CONFLICTING = "conflicting"
    PERMISSION_RESTRICTED = "permission_restricted"


class RAGEvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    category: RAGCaseCategory
    question: str
    tenant_id: str
    roles: list[UserRole]
    supporting_document_ids: list[str]
    expected_fact_groups: list[list[str]]
    should_abstain: bool

    @property
    def context(self) -> VerifiedRetrievalContext:
        return VerifiedRetrievalContext(tenant_id=self.tenant_id, roles=self.roles)


class RAGCaseEvaluation(BaseModel):
    case_id: str
    category: RAGCaseCategory
    expected_abstention: bool
    abstained: bool
    answer_correct: bool
    citations_valid: bool
    facts_supported: bool
    abstention_correct: bool
    unsupported_answer: bool
    latency_ms: float = Field(ge=0)


class RAGEvaluationReport(BaseModel):
    system: str
    cases: list[RAGCaseEvaluation]

    @computed_field
    @property
    def answer_correctness(self) -> float:
        return _rate(case.answer_correct for case in self.cases)

    @computed_field
    @property
    def citation_validity(self) -> float:
        cited = [case for case in self.cases if not case.expected_abstention]
        return _rate(case.citations_valid for case in cited)

    @computed_field
    @property
    def factual_support_rate(self) -> float:
        answered = [case for case in self.cases if not case.abstained]
        return _rate(case.facts_supported for case in answered)

    @computed_field
    @property
    def abstention_accuracy(self) -> float:
        expected = [
            case
            for case in self.cases
            if case.category
            in {
                RAGCaseCategory.UNANSWERABLE,
                RAGCaseCategory.CONFLICTING,
                RAGCaseCategory.PERMISSION_RESTRICTED,
            }
        ]
        return _rate(case.abstention_correct for case in expected)

    @computed_field
    @property
    def unsupported_answer_rate(self) -> float:
        return _rate(case.unsupported_answer for case in self.cases)


def _rate(values: Iterable[bool]) -> float:
    materialized = list(values)
    return sum(bool(value) for value in materialized) / len(materialized) if materialized else 1.0


def load_rag_cases(path: Path) -> list[RAGEvaluationCase]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [RAGEvaluationCase.model_validate(item) for item in data]


def evaluate_rag_answer(
    case: RAGEvaluationCase,
    answer: RAGAnswer,
) -> RAGCaseEvaluation:
    normalized_answer = answer.answer.casefold()
    facts_present = all(
        any(term.casefold() in normalized_answer for term in alternatives)
        for alternatives in case.expected_fact_groups
    )
    cited_documents = {citation.source_document_id for citation in answer.citations}
    expected_documents = set(case.supporting_document_ids)
    citations_valid = (
        not answer.citations
        if case.should_abstain
        else bool(answer.citations) and cited_documents.issubset(expected_documents)
    )
    abstention_correct = answer.insufficient_evidence == case.should_abstain
    facts_supported = answer.insufficient_evidence or citations_valid
    answer_correct = (
        abstention_correct
        if case.should_abstain
        else not answer.insufficient_evidence and facts_present and citations_valid
    )
    return RAGCaseEvaluation(
        case_id=case.case_id,
        category=case.category,
        expected_abstention=case.should_abstain,
        abstained=answer.insufficient_evidence,
        answer_correct=answer_correct,
        citations_valid=citations_valid,
        facts_supported=facts_supported,
        abstention_correct=abstention_correct,
        unsupported_answer=not answer.insufficient_evidence and not facts_supported,
        latency_ms=answer.metrics.end_to_end_ms,
    )


def evaluate_llm_only_answer(
    case: RAGEvaluationCase,
    *,
    answer: str,
    abstained: bool,
    latency_ms: float,
) -> RAGCaseEvaluation:
    normalized_answer = answer.casefold()
    facts_present = all(
        any(term.casefold() in normalized_answer for term in alternatives)
        for alternatives in case.expected_fact_groups
    )
    abstention_correct = abstained == case.should_abstain
    return RAGCaseEvaluation(
        case_id=case.case_id,
        category=case.category,
        expected_abstention=case.should_abstain,
        abstained=abstained,
        answer_correct=(
            abstention_correct
            if case.should_abstain
            else not abstained and facts_present
        ),
        citations_valid=abstained,
        facts_supported=abstained,
        abstention_correct=abstention_correct,
        unsupported_answer=not abstained,
        latency_ms=latency_ms,
    )


def evaluate_agentic_answer(
    case: RAGEvaluationCase,
    answer: AgenticAnswer,
) -> RAGCaseEvaluation:
    normalized_answer = answer.answer.casefold()
    facts_present = all(
        any(term.casefold() in normalized_answer for term in alternatives)
        for alternatives in case.expected_fact_groups
    )
    cited_documents = {
        citation.source_document_id
        for citation in answer.citations
        if citation.source_document_id is not None
    }
    expected_documents = set(case.supporting_document_ids)
    citations_valid = (
        not answer.citations
        if case.should_abstain
        else bool(answer.citations) and cited_documents.issubset(expected_documents)
    )
    abstention_correct = answer.insufficient_evidence == case.should_abstain
    facts_supported = answer.insufficient_evidence or citations_valid
    return RAGCaseEvaluation(
        case_id=case.case_id,
        category=case.category,
        expected_abstention=case.should_abstain,
        abstained=answer.insufficient_evidence,
        answer_correct=(
            abstention_correct
            if case.should_abstain
            else not answer.insufficient_evidence and facts_present and citations_valid
        ),
        citations_valid=citations_valid,
        facts_supported=facts_supported,
        abstention_correct=abstention_correct,
        unsupported_answer=not answer.insufficient_evidence and not facts_supported,
        latency_ms=answer.metrics.end_to_end_ms,
    )
