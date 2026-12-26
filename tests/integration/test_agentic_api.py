from fastapi.testclient import TestClient

from app.main import app
from app.models.agentic import AgenticAnswer, AgenticMetrics, QueryPlan, RetrievalRoute
from app.services.agentic_runtime import get_agentic_service
from tests.auth_helpers import auth_headers


client = TestClient(app)


class FakeAgenticService:
    def answer(self, *, question: str, context: object) -> AgenticAnswer:
        assert question == "hello"
        assert getattr(context, "tenant_id") == "TENANT-001"
        assert str(getattr(context, "roles")[0]) == "claims_manager"
        return AgenticAnswer(
            answer="Hello. Ask me about a claim or policy.",
            citations=[],
            insufficient_evidence=True,
            plan=QueryPlan(route=RetrievalRoute.NO_RETRIEVAL, subqueries=[]),
            trace=[],
            metrics=AgenticMetrics(
                planning_ms=1,
                execution_ms=0,
                context_ms=0,
                generation_ms=0,
                end_to_end_ms=1,
                tool_calls=0,
                evidence_count=0,
                evidence_tokens=0,
                partial_failure=False,
            ),
        )


def test_agentic_endpoint_propagates_authenticated_identity() -> None:
    app.dependency_overrides[get_agentic_service] = lambda: FakeAgenticService()
    try:
        response = client.post(
            "/api/v1/agentic/query",
            headers=auth_headers(client),
            json={"question": "hello"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["plan"]["route"] == "no_retrieval"
    assert response.json()["metrics"]["tool_calls"] == 0
