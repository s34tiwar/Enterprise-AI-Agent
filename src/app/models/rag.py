"""Validated contracts for grounded retrieval-augmented generation."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.llm import LLMMetrics


class RAGModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EvidenceSourceType(StrEnum):
    DOCUMENT = "document"
    CRM = "crm"


class RAGRequest(RAGModel):
    question: str = Field(min_length=1, max_length=4000)
    top_k: int | None = Field(default=None, ge=1, le=50)


class RetrievedEvidence(RAGModel):
    citation_id: str = Field(pattern=r"^E\d+$")
    chunk_id: str = Field(min_length=1)
    source_type: EvidenceSourceType = EvidenceSourceType.DOCUMENT
    source_document_id: str | None = Field(default=None, min_length=1)
    record_id: str | None = Field(default=None, min_length=1)
    source_title: str = Field(min_length=1)
    source_uri: str = Field(min_length=1)
    content: str = Field(min_length=1)
    score: float = Field(ge=-1, le=1)
    page_number: int | None = Field(default=None, ge=1)
    section_path: list[str] = Field(default_factory=list)
    source_reference: str | None = None
    truncated: bool = False

    @model_validator(mode="after")
    def source_identity_is_present(self) -> Self:
        if self.source_type is EvidenceSourceType.DOCUMENT and not self.source_document_id:
            raise ValueError("document evidence requires source_document_id")
        if self.source_type is EvidenceSourceType.CRM and not self.record_id:
            raise ValueError("CRM evidence requires record_id")
        return self


class RAGCitation(RAGModel):
    citation_id: str = Field(pattern=r"^E\d+$")
    chunk_id: str = Field(min_length=1)
    source_type: EvidenceSourceType = EvidenceSourceType.DOCUMENT
    source_document_id: str | None = Field(default=None, min_length=1)
    record_id: str | None = Field(default=None, min_length=1)
    source_title: str = Field(min_length=1)
    source_uri: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    section_path: list[str] = Field(default_factory=list)
    source_reference: str | None = None

    @model_validator(mode="after")
    def source_identity_is_present(self) -> Self:
        if self.source_type is EvidenceSourceType.DOCUMENT and not self.source_document_id:
            raise ValueError("document citation requires source_document_id")
        if self.source_type is EvidenceSourceType.CRM and not self.record_id:
            raise ValueError("CRM citation requires record_id")
        return self


class GroundedGeneration(RAGModel):
    answer: str = Field(min_length=1)
    citation_ids: list[str] = Field(default_factory=list)
    insufficient_evidence: bool

    @model_validator(mode="after")
    def grounded_answers_require_citations(self) -> Self:
        if not self.insufficient_evidence and not self.citation_ids:
            raise ValueError("a grounded answer requires at least one citation")
        if len(self.citation_ids) != len(set(self.citation_ids)):
            raise ValueError("citation IDs must be unique")
        return self


class RAGMetrics(RAGModel):
    retrieval_ms: float = Field(ge=0)
    context_building_ms: float = Field(ge=0)
    generation_ms: float = Field(ge=0)
    end_to_end_ms: float = Field(ge=0)
    retrieved_evidence_count: int = Field(ge=0)
    included_evidence_count: int = Field(ge=0)
    evidence_token_count: int = Field(ge=0)
    context_truncated: bool
    top_k: int = Field(ge=1)
    llm: LLMMetrics | None = None


class RAGAnswer(RAGModel):
    answer: str = Field(min_length=1)
    citations: list[RAGCitation]
    insufficient_evidence: bool
    metrics: RAGMetrics

    @model_validator(mode="after")
    def answer_and_citations_are_consistent(self) -> Self:
        if not self.insufficient_evidence and not self.citations:
            raise ValueError("a grounded answer requires verified citations")
        return self


class RAGContext(RAGModel):
    evidence: list[RetrievedEvidence]
    rendered: str
    estimated_tokens: int = Field(ge=0)
    truncated: bool
