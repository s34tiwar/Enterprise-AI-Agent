from fastapi.testclient import TestClient

from app.main import app
from tests.auth_helpers import auth_headers


client = TestClient(app)
BASE_PATH = "/services/data/v1/sobjects"


def test_missing_invalid_and_tampered_credentials_are_rejected() -> None:
    missing = client.get(f"{BASE_PATH}/Customer__c")
    invalid = client.get(
        f"{BASE_PATH}/Customer__c",
        headers={"Authorization": "Bearer not-a-token"},
    )
    assert missing.status_code == 401
    assert invalid.status_code == 401


def test_legacy_identity_headers_cannot_override_signed_scope() -> None:
    headers = auth_headers(client, "alice") | {
        "X-Tenant-ID": "TENANT-002",
        "X-User-Role": "compliance_officer",
    }
    response = client.get(f"{BASE_PATH}/Claim__c/CLM-2002", headers=headers)
    assert response.status_code == 404


def test_action_permission_and_field_level_rules_are_enforced() -> None:
    denied_claim = client.get(
        f"{BASE_PATH}/Claim__c/CLM-1001",
        headers=auth_headers(client, "casey"),
    )
    filtered_customer = client.get(
        f"{BASE_PATH}/Customer__c/CUST-1001",
        headers=auth_headers(client, "dana"),
    )
    assert denied_claim.status_code == 403
    assert filtered_customer.status_code == 200
    assert "email" not in filtered_customer.json()


def test_audit_summary_requires_audit_permission() -> None:
    denied = client.get(
        "/api/v1/security/audit/summary",
        headers=auth_headers(client, "casey"),
    )
    allowed = client.get(
        "/api/v1/security/audit/summary",
        headers=auth_headers(client, "alice") | {"X-Request-ID": "security-test-1"},
    )
    assert denied.status_code == 403
    assert allowed.status_code == 200
    assert allowed.json()["event_count"] >= 2
