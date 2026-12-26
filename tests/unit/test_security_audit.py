from app.models.security import AuditDecision
from app.services.security_audit import SecurityAuditLogger
from app.repositories.crm import CRMRepository
from app.services.crm_agent import CRMToolExecutor
from app.models.crm import UserRole


def test_audit_events_include_decisions_but_not_sensitive_content() -> None:
    audit = SecurityAuditLogger()
    event = audit.record(
        request_id="req-1",
        identity_reference="USR-001",
        action="tool.get_claim",
        resource_scope="TENANT-001",
        decision=AuditDecision.DENY,
        reason="tenant_scope_mismatch",
        duration_ms=1,
        metadata={"evidence_count": 0},
    )

    serialized = event.model_dump_json()
    assert event.request_id == "req-1"
    assert audit.counters()["deny:tool.get_claim"] == 1
    assert "password" not in serialized
    assert "document content" not in serialized


def test_tool_denial_audit_preserves_request_identity_without_arguments() -> None:
    audit = SecurityAuditLogger()
    executor = CRMToolExecutor(CRMRepository(), audit=audit)
    executor.execute(
        tool_name="delete_claim",
        arguments={"claim_id": "CLM-1001", "secret": "must-not-log"},
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
        identity_reference="USR-001",
        request_id="req-tool-deny",
    )
    event = audit.events()[0]
    assert event.request_id == "req-tool-deny"
    assert event.identity_reference == "USR-001"
    assert event.decision is AuditDecision.DENY
    assert "must-not-log" not in event.model_dump_json()
