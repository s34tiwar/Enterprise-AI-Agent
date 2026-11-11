from datetime import datetime

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check_returns_service_status() -> None:
    response = client.get("/health")

    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["service"] == "enterprise-knowledge-ai-agent"
    assert payload["version"] == "0.1.0"
    assert datetime.fromisoformat(payload["timestamp"]).tzinfo is not None