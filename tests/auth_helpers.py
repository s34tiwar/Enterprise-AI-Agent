from fastapi.testclient import TestClient


CREDENTIALS = {
    "alice": ("Demo-Claims-2026!", "TENANT-001", "claims_manager"),
    "casey": ("Demo-Service-2026!", "TENANT-001", "customer_service"),
    "bob": ("Demo-Tenant2-2026!", "TENANT-002", "claims_manager"),
    "dana": ("Demo-Adjuster-2026!", "TENANT-001", "claims_adjuster"),
}


def auth_headers(client: TestClient, username: str = "alice") -> dict[str, str]:
    password, tenant_id, role = CREDENTIALS[username]
    response = client.post(
        "/api/v1/auth/token",
        json={
            "username": username,
            "password": password,
            "tenant_id": tenant_id,
            "role": role,
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
