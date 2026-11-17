from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
BASE_PATH = "/services/data/v1/sobjects"


def test_list_customers_is_tenant_scoped() -> None:
    response = client.get(
        f"{BASE_PATH}/Customer__c",
        params={"tenant_id": "TENANT-001", "role": "customer_service"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_size"] == 3
    assert payload["done"] is True
    assert {
        record["tenant_id"] for record in payload["records"]
    } == {"TENANT-001"}


def test_claim_list_is_filtered_by_role() -> None:
    response = client.get(
        f"{BASE_PATH}/Claim__c",
        params={"tenant_id": "TENANT-001", "role": "claims_adjuster"},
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
        params={"tenant_id": "TENANT-001", "role": "claims_manager"},
    )

    assert response.status_code == 200
    assert response.json()["delay_reason"] == (
        "Attending physician statement has not been received."
    )


def test_get_claim_hides_cross_tenant_record() -> None:
    response = client.get(
        f"{BASE_PATH}/Claim__c/CLM-2002",
        params={"tenant_id": "TENANT-001", "role": "claims_manager"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Claim record not found"


def test_get_case_hides_record_from_unauthorized_role() -> None:
    response = client.get(
        f"{BASE_PATH}/Case/CASE-1003",
        params={"tenant_id": "TENANT-001", "role": "customer_service"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Case record not found"


def test_invalid_role_is_rejected() -> None:
    response = client.get(
        f"{BASE_PATH}/Customer__c",
        params={"tenant_id": "TENANT-001", "role": "administrator"},
    )

    assert response.status_code == 422
