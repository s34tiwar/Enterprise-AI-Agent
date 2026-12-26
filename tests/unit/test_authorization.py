from datetime import UTC, datetime, timedelta

import pytest

from app.models.crm import UserRole
from app.models.security import Permission, UserContext
from app.repositories.crm import CRMRepository
from app.services.authorization import AuthorizationDenied, AuthorizationPolicy


def user(role: UserRole = UserRole.CUSTOMER_SERVICE) -> UserContext:
    policy = AuthorizationPolicy()
    return UserContext(
        user_id="USR-TEST",
        username="test",
        tenant_memberships={"TENANT-001": [role]},
        active_tenant_id="TENANT-001",
        active_role=role,
        permissions=policy.permissions_for_role(role),
        token_id="token",
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )


def test_policy_denies_by_default_and_enforces_tenant_role_and_global_scope() -> None:
    policy = AuthorizationPolicy()
    customer_service = user()

    assert policy.decide(customer_service, Permission.CRM_CLAIM_READ).allowed is False
    assert policy.decide(
        customer_service,
        Permission.KNOWLEDGE_SEARCH,
        resource_tenant_id="TENANT-002",
    ).reason == "tenant_scope_mismatch"
    assert policy.decide(
        customer_service,
        Permission.KNOWLEDGE_SEARCH,
        resource_tenant_id="GLOBAL",
        allowed_roles=[UserRole.CUSTOMER_SERVICE],
    ).allowed is True
    assert policy.decide(
        customer_service,
        Permission.KNOWLEDGE_SEARCH,
        resource_tenant_id="GLOBAL",
        allowed_roles=[UserRole.CLAIMS_MANAGER],
    ).reason == "role_not_allowed"
    with pytest.raises(AuthorizationDenied):
        policy.require(customer_service, Permission.CRM_CLAIM_READ)


def test_field_level_policy_redacts_sensitive_customer_and_claim_fields() -> None:
    repository = CRMRepository()
    adjuster = user(UserRole.CLAIMS_ADJUSTER)
    customer = repository.get_customer("CUST-1001", "TENANT-001", adjuster.active_role)
    claim = repository.get_claim("CLM-1001", "TENANT-001", adjuster.active_role)
    assert customer is not None and claim is not None

    filtered_customer = AuthorizationPolicy.filter_crm_fields(customer, adjuster)
    filtered_claim = AuthorizationPolicy.filter_crm_fields(claim, user())

    assert "email" not in filtered_customer
    assert "policy_number" not in filtered_claim
    assert "amount_claimed" not in filtered_claim
