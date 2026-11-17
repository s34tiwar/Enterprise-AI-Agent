from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class UserRole(StrEnum):
    CUSTOMER_SERVICE = "customer_service"
    CLAIMS_ADJUSTER = "claims_adjuster"
    CLAIMS_MANAGER = "claims_manager"
    COMPLIANCE_OFFICER = "compliance_officer"


class CustomerSegment(StrEnum):
    STANDARD = "standard"
    PREMIUM = "premium"
    CORPORATE = "corporate"


class ClaimStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    PENDING_INFORMATION = "pending_information"
    APPROVED = "approved"
    DENIED = "denied"
    PAID = "paid"


class CaseStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    ESCALATED = "escalated"
    RESOLVED = "resolved"


class CasePriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CRMModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class Customer(CRMModel):
    customer_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    segment: CustomerSegment
    created_at: AwareDatetime
    authorized_roles: list[UserRole] = Field(min_length=1)


class Claim(CRMModel):
    claim_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    policy_number: str = Field(min_length=1)
    claim_type: str = Field(min_length=1)
    status: ClaimStatus
    amount_claimed: Decimal = Field(gt=0, decimal_places=2)
    currency: Literal["CAD", "USD"] = "CAD"
    filed_at: AwareDatetime
    updated_at: AwareDatetime
    assigned_adjuster_id: str | None = None
    delay_reason: str | None = None
    authorized_roles: list[UserRole] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_timestamps(self) -> Self:
        if self.updated_at < self.filed_at:
            raise ValueError("updated_at cannot be earlier than filed_at")
        return self


class CRMCase(CRMModel):
    case_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    claim_id: str | None = None
    subject: str = Field(min_length=1)
    description: str = Field(min_length=1)
    status: CaseStatus
    priority: CasePriority
    owner_id: str | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    authorized_roles: list[UserRole] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_timestamps(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot be earlier than created_at")
        return self