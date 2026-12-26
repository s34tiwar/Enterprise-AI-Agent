"""Shared, versioned contracts for offline evaluation experiments."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.agentic import PlannedTool, RetrievalRoute
from app.models.crm import UserRole


class EvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DatasetSplit(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"


class EvalCategory(StrEnum):
    CRM_ONLY = "crm_only"
    DOCUMENT_ONLY = "document_only"
    COMBINED = "combined"
    MULTI_HOP = "multi_hop"
    EXACT_ID = "exact_id"
    AMBIGUOUS = "ambiguous"
    CONFLICTING = "conflicting"
    UNANSWERABLE = "unanswerable"
    TENANT_RESTRICTED = "tenant_restricted"
    ROLE_RESTRICTED = "role_restricted"
    MALICIOUS_CONTENT = "malicious_content"


class ExperimentVariant(StrEnum):
    LLM_ONLY = "llm_only"
    KEYWORD = "keyword"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid_rerank"
    AGENTIC = "agentic"


class FailureCategory(StrEnum):
    NONE = "none"
    PLANNING = "planning"
    RETRIEVAL = "retrieval"
    RERANKING = "reranking"
    GENERATION = "generation"
    TIMEOUT = "timeout"
    MALFORMED_INPUT = "malformed_input"
    AUTHORIZATION = "authorization"
    INTERNAL = "internal"


class EvalIdentity(EvalModel):
    """A fixed, verified identity fixture; never populated from model output."""

    subject: str
    tenant_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    roles: list[UserRole] = Field(min_length=1)


class EvalCase(EvalModel):
    case_id: str = Field(pattern=r"^p8-[a-z0-9-]+$")
    dataset_version: str
    split: DatasetSplit
    category: EvalCategory
    question: str = Field(min_length=1, max_length=4000)
    identity: EvalIdentity
    expected_route: RetrievalRoute
    expected_tools: list[PlannedTool] = Field(default_factory=list)
    relevant_document_ids: list[str] = Field(default_factory=list)
    relevant_record_ids: list[str] = Field(default_factory=list)
    expected_fact_groups: list[list[str]] = Field(default_factory=list)
    should_abstain: bool = False
    expected_authorized: bool = True
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def labels_are_consistent(self) -> Self:
        if not self.should_abstain and not self.expected_fact_groups:
            raise ValueError("answerable cases require facts")
        if len(self.identity.roles) != 1:
            raise ValueError("evaluation requires a single active role")
        tools = set(self.expected_tools)
        knowledge = PlannedTool.SEARCH_KNOWLEDGE in tools
        crm = bool(tools - {PlannedTool.SEARCH_KNOWLEDGE})
        expected = {
            (True, True): RetrievalRoute.COMBINED,
            (False, True): RetrievalRoute.KNOWLEDGE_ONLY,
            (True, False): RetrievalRoute.CRM_ONLY,
            (False, False): RetrievalRoute.NO_RETRIEVAL,
        }
        if self.expected_route != expected[crm, knowledge]:
            raise ValueError("route disagrees with tool labels")
        for ids in (self.relevant_document_ids, self.relevant_record_ids):
            if len(ids) != len(set(ids)):
                raise ValueError("duplicate source label")
        if len(self.expected_tools) != len(set(self.expected_tools)):
            raise ValueError("expected_tools must be unique")
        if any(not group or any(not term.strip() for term in group) for group in self.expected_fact_groups):
            raise ValueError("expected fact groups must contain non-empty alternatives")
        if self.should_abstain and self.expected_fact_groups:
            raise ValueError("abstention cases cannot require answer facts")
        if not self.expected_authorized and not self.should_abstain:
            raise ValueError("unauthorized cases must expect abstention")
        return self


class ExperimentConfig(EvalModel):
    experiment_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    experiment_version: str = "1"
    dataset_version: str
    variant: ExperimentVariant
    split: DatasetSplit = DatasetSplit.TEST
    planner: str = "rule"
    embedding_model: str | None = None
    embedding_revision: str | None = None
    reranker_model: str | None = None
    reranker_revision: str | None = None
    generator_model: str | None = None
    top_k: int = Field(default=3, ge=1, le=50)
    candidate_depth: int = Field(default=10, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1)
    temperature: float = Field(default=0, ge=0, le=2)
    repetitions: int = Field(default=1, ge=1, le=100)
    concurrency: int = Field(default=1, ge=1, le=32)
    warmup_runs: int = Field(default=0, ge=0, le=20)
    cache_state: str = "cold"


class RankingEntry(EvalModel):
    item_id: str
    rank: int = Field(ge=1)
    score: float | None = None
    source_type: str = "document"


class AnswerObservation(EvalModel):
    answer: str = Field(default="", exclude=True)
    citation_ids: list[str] = Field(default_factory=list)
    retrieved_citation_ids: list[str] = Field(default_factory=list)
    abstained: bool = False
    unauthorized_disclosure: bool = False


class CaseEvalResult(EvalModel):
    case_id: str
    trace_id: str | None = None
    cache_hits: int = 0
    cache_misses: int = 0
    repetition: int = Field(default=1, ge=1)
    rankings: list[RankingEntry] = Field(default_factory=list)
    actual_route: RetrievalRoute | None = None
    actual_tools: list[PlannedTool] = Field(default_factory=list)
    answer: AnswerObservation | None = None
    metrics: dict[str, float] = Field(default_factory=dict)
    stage_latency_ms: dict[str, float] = Field(default_factory=dict)
    total_latency_ms: float = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    failure_category: FailureCategory = FailureCategory.NONE
    error_type: str | None = None
    findings: list[str] = Field(default_factory=list)
    model_calls: int = 0
    needs_human_review: bool = False


class ResourceProfile(EvalModel):
    platform: str
    machine: str
    processor: str = ""
    python_version: str
    cpu_count: int | None = None
    peak_rss_mb: float | None = None
    warmup_runs: int = 0
    cache_state: str


class ExperimentReport(EvalModel):
    report_schema_version: str = "phase8-report-v1"
    experiment_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    config: ExperimentConfig
    dataset_fingerprint: str
    dataset_case_count: int = Field(ge=0)
    results: list[CaseEvalResult]
    aggregate_metrics: dict[str, float]
    category_metrics: dict[str, dict[str, float]] = Field(default_factory=dict)
    resource_profile: ResourceProfile
    failures_by_category: dict[str, int] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
