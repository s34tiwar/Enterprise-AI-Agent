"""Trusted identity, authorization, and audit contracts."""

from datetime import datetime
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.models.crm import UserRole


class SecurityModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Permission(StrEnum):
    CRM_CUSTOMER_READ = "crm.customer.read"
    CRM_CLAIM_READ = "crm.claim.read"
    CRM_CASE_READ = "crm.case.read"
    KNOWLEDGE_SEARCH = "knowledge.search"
    RAG_QUERY = "rag.query"
    AGENT_QUERY = "agent.query"
    AGENTIC_QUERY = "agentic.query"
    AUDIT_READ = "audit.read"


class UserContext(SecurityModel):
    user_id: str
    username: str
    tenant_memberships: dict[str, list[UserRole]]
    active_tenant_id: str
    active_role: UserRole
    permissions: set[Permission]
    token_id: str
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def active_scope_is_a_membership(self) -> "UserContext":
        if self.active_role not in self.tenant_memberships.get(self.active_tenant_id, []):
            raise ValueError("active tenant and role are not an authorized membership")
        return self


class LocalUserRecord(SecurityModel):
    user_id: str
    username: str
    password_salt: str = Field(pattern=r"^[0-9a-f]+$")
    password_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    tenant_memberships: dict[str, list[UserRole]]
    enabled: bool


class TokenRequest(SecurityModel):
    username: str = Field(min_length=1)
    password: SecretStr
    tenant_id: str = Field(min_length=1)
    role: UserRole


class TokenResponse(SecurityModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: AwareDatetime


class AuthorizationDecision(SecurityModel):
    allowed: bool
    action: Permission
    reason: str
    resource_tenant_id: str | None = None


class AuditDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ERROR = "error"


class SecurityAuditEvent(SecurityModel):
    timestamp: AwareDatetime
    request_id: str
    identity_reference: str
    action: str
    resource_scope: str | None = None
    decision: AuditDecision
    reason: str
    duration_ms: float = Field(ge=0)
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)
