"""Security observability endpoints exposing counters, never sensitive content."""

from fastapi import APIRouter

from app.api.security import Audit, CurrentUser, Policy, RequestId, require_action
from app.models.security import Permission

router = APIRouter(prefix="/api/v1/security", tags=["security"])


@router.get("/audit/summary")
def audit_summary(
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
) -> dict[str, object]:
    require_action(
        user=user,
        action=Permission.AUDIT_READ,
        request_id=request_id,
        policy=policy,
        audit=audit,
        resource_tenant_id=user.active_tenant_id,
    )
    return {"counts": audit.counters(), "event_count": len(audit.events())}
