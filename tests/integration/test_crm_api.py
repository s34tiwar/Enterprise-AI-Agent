from fastapi.testclient import TestClient

from app.main import app
from tests.auth_helpers import auth_headers

client = TestClient(app)
BASE_PATH = "/services/data/v1/sobjects"


def test_list_customers_is_tenant_scoped() -> None:
    response = client.get(
        f"{BASE_PATH}/Customer__c",
        headers=auth_headers(client, "casey"),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_size"] == 3
    assert {
        record["tenant_id"] for record in payload["records"]
    } == {"TENANT-001"}


def test_claim_list_is_filtered_by_role() -> None:
    response = client.get(
        f"{BASE_PATH}/Claim__c",
        headers=auth_headers(client, "dana"),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_size"] == 2
    assert {record["claim_id"] for record in payload["records"]} == {
        "CLM-1001",
        "CLM-1002",
    }


def test_get_claim_returns_authorized_record() -> None:
    response = client.get(
        f"{BASE_PATH}/Claim__c/CLM-1001",
        headers=auth_headers(client, "alice"),
    )

    assert response.status_code == 200
    assert response.json()["delay_reason"] == (
        "Attending physician statement has not been received."
    )


def test_get_claim_hides_cross_tenant_record() -> None:
    response = client.get(
        f"{BASE_PATH}/Claim__c/CLM-2002",
        headers=auth_headers(client, "alice"),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Claim record not found"


def test_get_case_hides_record_from_unauthorized_role() -> None:
    response = client.get(
        f"{BASE_PATH}/Case/CASE-1003",
        headers=auth_headers(client, "casey"),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Case record not found"


def test_unverified_scope_is_rejected_during_login() -> None:
    response = client.post(
        "/api/v1/auth/token",
        json={
            "username": "casey",
            "password": "Demo-Service-2026!",
            "tenant_id": "TENANT-002",
            "role": "claims_manager",
        },
    )

    assert response.status_code == 401
