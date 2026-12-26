"""Validated contracts for embeddings, indexing, and semantic retrieval."""

import math
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.crm import UserRole
from app.models.document import DocumentChunk


class RetrievalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class IndexingStatus(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    DELETED = "deleted"


class VerifiedRetrievalContext(RetrievalModel):
    """Identity produced by a trusted authentication/authorization layer."""

    tenant_id: str = Field(min_length=1)
    roles: list[UserRole] = Field(min_length=1)
    identity_reference: str = "system"
    request_id: str = "internal"

    @field_validator("roles")
    @classmethod
    def roles_are_unique(cls, roles: list[UserRole]) -> list[UserRole]:
        if len(roles) != len(set(roles)):
            raise ValueError("roles cannot contain duplicates")
        return roles


class ChunkEmbedding(RetrievalModel):
    chunk: DocumentChunk
    vector: list[float] = Field(min_length=1)
    embedding_model: str = Field(min_length=1)
    embedding_revision: str = Field(min_length=1)
    vector_dimension: int = Field(gt=0)
    record_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("vector")
    @classmethod
    def vector_values_must_be_finite(cls, vector: list[float]) -> list[float]:
        if not all(math.isfinite(value) for value in vector):
            raise ValueError("embedding vector must contain only finite values")
        return vector

    @model_validator(mode="after")
    def dimension_must_match_vector(self) -> Self:
        if len(self.vector) != self.vector_dimension:
            raise ValueError("vector_dimension does not match vector length")
        return self


class EmbeddingBatchStatistics(RetrievalModel):
    embedding_model: str
    embedding_revision: str
    vector_dimension: int = Field(gt=0)
    text_count: int = Field(ge=0)
    elapsed_ms: float = Field(ge=0)
    texts_per_second: float = Field(ge=0)


class EmbeddingBatch(RetrievalModel):
    vectors: list[list[float]]
    statistics: EmbeddingBatchStatistics


class IndexingStatistics(RetrievalModel):
    status: IndexingStatus
    source_document_id: str
    embedded_chunks: int = Field(ge=0)
    skipped_chunks: int = Field(ge=0)
    deleted_chunks: int = Field(ge=0)
    elapsed_ms: float = Field(ge=0)
    chunks_per_second: float = Field(ge=0)


class SemanticSearchResult(RetrievalModel):
    score: float = Field(ge=-1.0, le=1.0)
    chunk_id: str
    source_document_id: str
    source_title: str
    source_uri: str
    content: str
    tenant_id: str
    version: str
    chunk_index: int = Field(ge=0)
    page_number: int | None = Field(default=None, ge=1)
    section_path: list[str] = Field(default_factory=list)
    source_reference: str | None = None

    @classmethod
    def from_embedding(
        cls,
        embedding: ChunkEmbedding,
        score: float,
    ) -> "SemanticSearchResult":
        return cls.from_chunk(embedding.chunk, score)

    @classmethod
    def from_chunk(
        cls,
        chunk: DocumentChunk,
        score: float,
    ) -> "SemanticSearchResult":
        return cls(
            score=max(-1.0, min(1.0, score)),
            chunk_id=chunk.chunk_id,
            source_document_id=chunk.source_document_id,
            source_title=chunk.source_title,
            source_uri=chunk.source_uri,
            content=chunk.content,
            tenant_id=chunk.tenant_id,
            version=chunk.version,
            chunk_index=chunk.chunk_index,
            page_number=chunk.page_number,
            section_path=chunk.section_path,
            source_reference=chunk.source_reference,
        )
