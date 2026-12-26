"""Central deny-by-default authorization and CRM field filtering."""

from pydantic import BaseModel

from app.models.crm import UserRole
from app.models.security import AuthorizationDecision, Permission, UserContext


ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.CUSTOMER_SERVICE: {
        Permission.CRM_CUSTOMER_READ,
        Permission.CRM_CASE_READ,
        Permission.KNOWLEDGE_SEARCH,
        Permission.RAG_QUERY,
        Permission.AGENT_QUERY,
        Permission.AGENTIC_QUERY,
    },
    UserRole.CLAIMS_ADJUSTER: {
        Permission.CRM_CUSTOMER_READ,
        Permission.CRM_CLAIM_READ,
        Permission.CRM_CASE_READ,
        Permission.KNOWLEDGE_SEARCH,
        Permission.RAG_QUERY,
        Permission.AGENT_QUERY,
        Permission.AGENTIC_QUERY,
    },
    UserRole.CLAIMS_MANAGER: {
        Permission.CRM_CUSTOMER_READ,
        Permission.CRM_CLAIM_READ,
        Permission.CRM_CASE_READ,
        Permission.KNOWLEDGE_SEARCH,
        Permission.RAG_QUERY,
        Permission.AGENT_QUERY,
        Permission.AGENTIC_QUERY,
        Permission.AUDIT_READ,
    },
    UserRole.COMPLIANCE_OFFICER: {
        Permission.CRM_CLAIM_READ,
        Permission.CRM_CASE_READ,
        Permission.KNOWLEDGE_SEARCH,
        Permission.RAG_QUERY,
        Permission.AGENT_QUERY,
        Permission.AGENTIC_QUERY,
        Permission.AUDIT_READ,
    },
}


TOOL_PERMISSIONS = {
    "get_customer": Permission.CRM_CUSTOMER_READ,
    "get_claim": Permission.CRM_CLAIM_READ,
    "get_case": Permission.CRM_CASE_READ,
    "search_knowledge": Permission.KNOWLEDGE_SEARCH,
}


class AuthorizationDenied(Exception):
    pass


class AuthorizationPolicy:
    global_tenant_id = "GLOBAL"

    @staticmethod
    def permissions_for_role(role: UserRole) -> set[Permission]:
        return set(ROLE_PERMISSIONS.get(role, set()))

    def decide(
        self,
        user: UserContext,
        action: Permission,
        *,
        resource_tenant_id: str | None = None,
        allowed_roles: list[UserRole] | None = None,
    ) -> AuthorizationDecision:
        if action not in user.permissions:
            return AuthorizationDecision(
                allowed=False,
                action=action,
                reason="missing_permission",
                resource_tenant_id=resource_tenant_id,
            )
        if resource_tenant_id not in {None, user.active_tenant_id, self.global_tenant_id}:
            return AuthorizationDecision(
                allowed=False,
                action=action,
                reason="tenant_scope_mismatch",
                resource_tenant_id=resource_tenant_id,
            )
        if allowed_roles is not None and user.active_role not in allowed_roles:
            return AuthorizationDecision(
                allowed=False,
                action=action,
                reason="role_not_allowed",
                resource_tenant_id=resource_tenant_id,
            )
        return AuthorizationDecision(
            allowed=True,
            action=action,
            reason="authorized",
            resource_tenant_id=resource_tenant_id,
        )

    def require(
        self,
        user: UserContext,
        action: Permission,
        *,
        resource_tenant_id: str | None = None,
        allowed_roles: list[UserRole] | None = None,
    ) -> AuthorizationDecision:
        decision = self.decide(
            user,
            action,
            resource_tenant_id=resource_tenant_id,
            allowed_roles=allowed_roles,
        )
        if not decision.allowed:
            raise AuthorizationDenied(decision.reason)
        return decision

    @staticmethod
    def filter_crm_fields(record: BaseModel, user: UserContext) -> dict[str, object]:
        data = record.model_dump(mode="json")
        if user.active_role is UserRole.CUSTOMER_SERVICE:
            for field in ("policy_number", "amount_claimed", "assigned_adjuster_id"):
                data.pop(field, None)
        if user.active_role not in {
            UserRole.CUSTOMER_SERVICE,
            UserRole.CLAIMS_MANAGER,
        }:
            data.pop("email", None)
        return data
