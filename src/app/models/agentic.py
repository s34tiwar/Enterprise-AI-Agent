"""Contracts for bounded planning, hybrid retrieval, and multi-source answers."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.llm import LLMMetrics
from app.models.rag import RAGCitation, RetrievedEvidence
from app.models.retrieval import SemanticSearchResult


class AgenticModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RetrievalRoute(StrEnum):
    CRM_ONLY = "crm_only"
    KNOWLEDGE_ONLY = "knowledge_only"
    COMBINED = "combined"
    NO_RETRIEVAL = "no_retrieval"


class PlannedTool(StrEnum):
    GET_CLAIM = "get_claim"
    GET_CUSTOMER = "get_customer"
    GET_CASE = "get_case"
    SEARCH_KNOWLEDGE = "search_knowledge"
    NO_RETRIEVAL = "no_retrieval"


class Subquery(AgenticModel):
    subquery_id: str = Field(pattern=r"^q[1-9]\d*$")
    query: str = Field(min_length=1, max_length=1000)
    tool: PlannedTool
    arguments: dict[str, str] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)

    @field_validator("depends_on")
    @classmethod
    def dependencies_are_unique(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("dependencies must be unique")
        return values


class QueryPlan(AgenticModel):
    route: RetrievalRoute
    subqueries: list[Subquery]
    requires_clarification: bool = False
    clarification_question: str | None = None

    @model_validator(mode="after")
    def validate_graph_and_route(self) -> Self:
        ids = [item.subquery_id for item in self.subqueries]
        if len(ids) != len(set(ids)):
            raise ValueError("subquery IDs must be unique")
        positions = {subquery_id: index for index, subquery_id in enumerate(ids)}
        seen_pairs: set[tuple[PlannedTool, str]] = set()
        for index, item in enumerate(self.subqueries):
            for dependency in item.depends_on:
                if dependency not in positions or positions[dependency] >= index:
                    raise ValueError("dependencies must reference an earlier subquery")
            pair = (item.tool, " ".join(item.query.casefold().split()))
            if pair in seen_pairs:
                raise ValueError("duplicate subqueries are not allowed")
            seen_pairs.add(pair)
        tools = {item.tool for item in self.subqueries}
        has_crm = bool(tools & {PlannedTool.GET_CLAIM, PlannedTool.GET_CUSTOMER, PlannedTool.GET_CASE})
        has_knowledge = PlannedTool.SEARCH_KNOWLEDGE in tools
        expected = (
            RetrievalRoute.COMBINED
            if has_crm and has_knowledge
            else RetrievalRoute.CRM_ONLY
            if has_crm
            else RetrievalRoute.KNOWLEDGE_ONLY
            if has_knowledge
            else RetrievalRoute.NO_RETRIEVAL
        )
        if self.route is not expected:
            raise ValueError("route does not match planned tools")
        if self.requires_clarification and not self.clarification_question:
            raise ValueError("clarification question is required")
        return self


class RankedDocumentCandidate(AgenticModel):
    result: SemanticSearchResult
    semantic_rank: int | None = Field(default=None, ge=1)
    keyword_rank: int | None = Field(default=None, ge=1)
    semantic_score: float | None = None
    keyword_score: float | None = None
    rrf_score: float = Field(ge=0)
    reranker_score: float | None = None


class TraceStatus(StrEnum):
    PLANNED = "planned"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class AgentTraceEvent(AgenticModel):
    subquery_id: str
    tool: PlannedTool
    status: TraceStatus
    duration_ms: float = Field(ge=0)
    evidence_count: int = Field(ge=0)
    error_type: str | None = None


class ExecutionOutcome(AgenticModel):
    evidence: list[RetrievedEvidence]
    trace: list[AgentTraceEvent]
    partial_failure: bool
    duration_ms: float = Field(ge=0)


class AgenticMetrics(AgenticModel):
    planning_ms: float = Field(ge=0)
    execution_ms: float = Field(ge=0)
    context_ms: float = Field(ge=0)
    generation_ms: float = Field(ge=0)
    end_to_end_ms: float = Field(ge=0)
    tool_calls: int = Field(ge=0)
    evidence_count: int = Field(ge=0)
    evidence_tokens: int = Field(ge=0)
    partial_failure: bool
    llm: LLMMetrics | None = None


class AgenticAnswer(AgenticModel):
    answer: str
    citations: list[RAGCitation]
    insufficient_evidence: bool
    plan: QueryPlan
    trace: list[AgentTraceEvent]
    metrics: AgenticMetrics


class AgenticRequest(AgenticModel):
    question: str = Field(min_length=1, max_length=4000)
