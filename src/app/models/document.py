"""Models for synthetic enterprise knowledge documents."""

from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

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
