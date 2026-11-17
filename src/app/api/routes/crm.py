"""Salesforce-style REST endpoints backed by synthetic CRM data."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.models.api import CollectionResponse
from app.models.crm import CRMCase, Claim, Customer, UserRole
from app.repositories.crm import CRMRepository

router = APIRouter(
    prefix="/services/data/v1/sobjects",
    tags=["mock-salesforce"],
)

TenantId = Annotated[
    str,
    Query(min_length=1, description="Tenant that owns the requested records"),
]
Role = Annotated[
    UserRole,
    Query(description="Role used to filter authorized records"),
]


@lru_cache
def get_crm_repository() -> CRMRepository:
    return CRMRepository()


Repository = Annotated[CRMRepository, Depends(get_crm_repository)]


@router.get("/Customer__c", response_model=CollectionResponse[Customer])
def list_customers(
    tenant_id: TenantId,
    role: Role,
    repository: Repository,
) -> CollectionResponse[Customer]:
    records = repository.list_customers(tenant_id, role)
    return CollectionResponse[Customer](total_size=len(records), records=records)


@router.get("/Customer__c/{customer_id}", response_model=Customer)
def get_customer(
    customer_id: str,
    tenant_id: TenantId,
    role: Role,
    repository: Repository,
) -> Customer:
    customer = repository.get_customer(customer_id, tenant_id, role)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer record not found",
        )
    return customer


@router.get("/Claim__c", response_model=CollectionResponse[Claim])
def list_claims(
    tenant_id: TenantId,
    role: Role,
    repository: Repository,
) -> CollectionResponse[Claim]:
    records = repository.list_claims(tenant_id, role)
    return CollectionResponse[Claim](total_size=len(records), records=records)


@router.get("/Claim__c/{claim_id}", response_model=Claim)
def get_claim(
    claim_id: str,
    tenant_id: TenantId,
    role: Role,
    repository: Repository,
) -> Claim:
    claim = repository.get_claim(claim_id, tenant_id, role)
    if claim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Claim record not found",
        )
    return claim


@router.get("/Case", response_model=CollectionResponse[CRMCase])
def list_cases(
    tenant_id: TenantId,
    role: Role,
    repository: Repository,
) -> CollectionResponse[CRMCase]:
    records = repository.list_cases(tenant_id, role)
    return CollectionResponse[CRMCase](total_size=len(records), records=records)


@router.get("/Case/{case_id}", response_model=CRMCase)
def get_case(
    case_id: str,
    tenant_id: TenantId,
    role: Role,
    repository: Repository,
) -> CRMCase:
    case = repository.get_case(case_id, tenant_id, role)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case record not found",
        )
    return case
