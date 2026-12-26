"""Models for synthetic enterprise documents and their ingested chunks."""

from enum import StrEnum
from typing import Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.crm import UserRole


class DocumentType(StrEnum):
    POLICY = "policy"
    PROCEDURE = "procedure"
    FAQ = "faq"
    KNOWLEDGE_ARTICLE = "knowledge_article"


class DocumentStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class SourceFormat(StrEnum):
    TXT = "txt"
    MARKDOWN = "markdown"
    PDF = "pdf"
    JSON = "json"


class ChunkingStrategy(StrEnum):
    FIXED = "fixed"
    RECURSIVE = "recursive"


class IngestionStatus(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    DELETED = "deleted"


class EnterpriseDocument(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    document_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    document_type: DocumentType
    status: DocumentStatus = DocumentStatus.ACTIVE
    content: str = Field(min_length=50)
    source_uri: str = Field(min_length=1)
    version: str = Field(pattern=r"^\d+\.\d+$")
    language: str = "en-CA"
    effective_at: AwareDatetime
    updated_at: AwareDatetime
    authorized_roles: list[UserRole] = Field(min_length=1)
    tags: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_timestamps(self) -> Self:
        if self.updated_at < self.effective_at:
            raise ValueError("updated_at cannot be earlier than effective_at")
        return self


class DocumentIngestionModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class TrustedDocumentMetadata(DocumentIngestionModel):
    """Authorization metadata supplied by trusted application code."""

    document_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    version: str = Field(pattern=r"^\d+\.\d+$")
    allowed_roles: list[UserRole] = Field(min_length=1)
    source_uri: str = Field(min_length=1)

    @field_validator("allowed_roles")
    @classmethod
    def roles_must_be_unique(cls, roles: list[UserRole]) -> list[UserRole]:
        if len(roles) != len(set(roles)):
            raise ValueError("allowed_roles cannot contain duplicates")
        return roles

    @classmethod
    def from_enterprise_document(
        cls,
        document: EnterpriseDocument,
    ) -> "TrustedDocumentMetadata":
        return cls(
            document_id=document.document_id,
            tenant_id=document.tenant_id,
            title=document.title,
            version=document.version,
            allowed_roles=document.authorized_roles,
            source_uri=document.source_uri,
        )


class ExtractedSection(DocumentIngestionModel):
    content: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    section_path: list[str] = Field(default_factory=list)
    source_reference: str | None = None
    source_start_offset: int = Field(default=0, ge=0)
    source_end_offset: int = Field(ge=0)

    @model_validator(mode="after")
    def end_must_follow_start(self) -> Self:
        if self.source_end_offset < self.source_start_offset:
            raise ValueError("source_end_offset cannot precede source_start_offset")
        return self


class LoadedDocument(DocumentIngestionModel):
    source_format: SourceFormat
    byte_size: int = Field(gt=0)
    sections: list[ExtractedSection] = Field(min_length=1)


class ChunkingConfig(DocumentIngestionModel):
    strategy: ChunkingStrategy = ChunkingStrategy.RECURSIVE
    chunk_size: int = Field(default=1000, gt=0)
    chunk_overlap: int = Field(default=100, ge=0)

    @model_validator(mode="after")
    def overlap_must_be_smaller_than_size(self) -> Self:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class ChunkFragment(DocumentIngestionModel):
    content: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    section_path: list[str] = Field(default_factory=list)
    source_reference: str | None = None
    source_start_offset: int = Field(ge=0)
    source_end_offset: int = Field(ge=0)

    @model_validator(mode="after")
    def fragment_end_must_follow_start(self) -> Self:
        if self.source_end_offset < self.source_start_offset:
            raise ValueError("source_end_offset cannot precede source_start_offset")
        return self


class DocumentChunk(DocumentIngestionModel):
    chunk_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_document_id: str = Field(min_length=1)
    source_title: str = Field(min_length=1)
    source_uri: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    allowed_roles: list[UserRole] = Field(min_length=1)
    version: str = Field(pattern=r"^\d+\.\d+$")
    chunk_index: int = Field(ge=0)
    content: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_format: SourceFormat
    page_number: int | None = Field(default=None, ge=1)
    section_path: list[str] = Field(default_factory=list)
    source_reference: str | None = None
    source_start_offset: int = Field(ge=0)
    source_end_offset: int = Field(ge=0)

    @field_validator("allowed_roles")
    @classmethod
    def chunk_roles_must_be_unique(cls, roles: list[UserRole]) -> list[UserRole]:
        if len(roles) != len(set(roles)):
            raise ValueError("allowed_roles cannot contain duplicates")
        return roles

    @model_validator(mode="after")
    def chunk_end_must_follow_start(self) -> Self:
        if self.source_end_offset < self.source_start_offset:
            raise ValueError("source_end_offset cannot precede source_start_offset")
        return self


class IngestionStatistics(DocumentIngestionModel):
    source_bytes: int = Field(ge=0)
    normalized_characters: int = Field(ge=0)
    section_count: int = Field(ge=0)
    chunk_count: int = Field(ge=0)
    minimum_chunk_characters: int = Field(ge=0)
    maximum_chunk_characters: int = Field(ge=0)
    average_chunk_characters: float = Field(ge=0)


class StoredDocumentChunks(DocumentIngestionModel):
    metadata: TrustedDocumentMetadata
    source_format: SourceFormat
    document_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    ingestion_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    chunking: ChunkingConfig
    chunks: list[DocumentChunk] = Field(min_length=1)
    statistics: IngestionStatistics

    @model_validator(mode="after")
    def chunks_must_match_trusted_metadata(self) -> Self:
        if self.statistics.chunk_count != len(self.chunks):
            raise ValueError("statistics chunk_count does not match stored chunks")
        for index, chunk in enumerate(self.chunks):
            if (
                chunk.chunk_index != index
                or chunk.tenant_id != self.metadata.tenant_id
                or chunk.source_document_id != self.metadata.document_id
                or chunk.version != self.metadata.version
                or chunk.allowed_roles != self.metadata.allowed_roles
                or chunk.source_uri != self.metadata.source_uri
            ):
                raise ValueError("chunk metadata does not match trusted document metadata")
        return self


class IngestionResult(DocumentIngestionModel):
    status: IngestionStatus
    document_id: str
    tenant_id: str
    document_content_hash: str | None = None
    chunks: list[DocumentChunk] = Field(default_factory=list)
    statistics: IngestionStatistics | None = None
