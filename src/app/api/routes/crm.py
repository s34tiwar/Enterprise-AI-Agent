"""Salesforce-style REST endpoints backed by synthetic CRM data."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.security import Audit, CurrentUser, Policy, RequestId, require_action

from app.models.security import Permission
from app.repositories.crm import CRMRepository

router = APIRouter(
    prefix="/services/data/v1/sobjects",
    tags=["mock-salesforce"],
)

@lru_cache
def get_crm_repository() -> CRMRepository:
    return CRMRepository()


Repository = Annotated[CRMRepository, Depends(get_crm_repository)]


@router.get("/Customer__c")
def list_customers(
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    repository: Repository,
) -> dict[str, object]:
    require_action(user=user, action=Permission.CRM_CUSTOMER_READ, request_id=request_id, policy=policy, audit=audit, resource_tenant_id=user.active_tenant_id)
    records = repository.list_customers(user.active_tenant_id, user.active_role)
    return {"total_size": len(records), "records": [policy.filter_crm_fields(record, user) for record in records]}


@router.get("/Customer__c/{customer_id}")
def get_customer(
    customer_id: str,
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    repository: Repository,
) -> dict[str, object]:
    require_action(user=user, action=Permission.CRM_CUSTOMER_READ, request_id=request_id, policy=policy, audit=audit, resource_tenant_id=user.active_tenant_id)
    customer = repository.get_customer(customer_id, user.active_tenant_id, user.active_role)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer record not found",
        )
    return policy.filter_crm_fields(customer, user)


@router.get("/Claim__c")
def list_claims(
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    repository: Repository,
) -> dict[str, object]:
    require_action(user=user, action=Permission.CRM_CLAIM_READ, request_id=request_id, policy=policy, audit=audit, resource_tenant_id=user.active_tenant_id)
    records = repository.list_claims(user.active_tenant_id, user.active_role)
    return {"total_size": len(records), "records": [policy.filter_crm_fields(record, user) for record in records]}


@router.get("/Claim__c/{claim_id}")
def get_claim(
    claim_id: str,
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    repository: Repository,
) -> dict[str, object]:
    require_action(user=user, action=Permission.CRM_CLAIM_READ, request_id=request_id, policy=policy, audit=audit, resource_tenant_id=user.active_tenant_id)
    claim = repository.get_claim(claim_id, user.active_tenant_id, user.active_role)
    if claim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Claim record not found",
        )
    return policy.filter_crm_fields(claim, user)


@router.get("/Case")
def list_cases(
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    repository: Repository,
) -> dict[str, object]:
    require_action(user=user, action=Permission.CRM_CASE_READ, request_id=request_id, policy=policy, audit=audit, resource_tenant_id=user.active_tenant_id)
    records = repository.list_cases(user.active_tenant_id, user.active_role)
    return {"total_size": len(records), "records": [policy.filter_crm_fields(record, user) for record in records]}


@router.get("/Case/{case_id}")
def get_case(
    case_id: str,
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    repository: Repository,
) -> dict[str, object]:
    require_action(user=user, action=Permission.CRM_CASE_READ, request_id=request_id, policy=policy, audit=audit, resource_tenant_id=user.active_tenant_id)
    case = repository.get_case(case_id, user.active_tenant_id, user.active_role)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case record not found",
        )
    return policy.filter_crm_fields(case, user)
