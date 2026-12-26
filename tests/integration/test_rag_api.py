from fastapi.testclient import TestClient

from app.api.routes.rag import get_rag_service
from app.main import app
from app.models.rag import RAGAnswer, RAGMetrics
from app.services.ollama_client import LLMTimeoutError
from app.services.rag_retrieval import DocumentRetrievalError
from tests.auth_helpers import auth_headers


client = TestClient(app)


class SuccessfulRAG:
    def answer(self, *, question: str, context: object, top_k: int | None) -> RAGAnswer:
        assert question == "What is the procedure?"
        assert getattr(context, "tenant_id") == "TENANT-001"
        assert str(getattr(context, "roles")[0]) == "claims_manager"
        assert top_k == 2
        return RAGAnswer(
            answer="Authorized answer.",
            citations=[
                {
                    "citation_id": "E1",
                    "chunk_id": "chunk-1",
                    "source_document_id": "DOC-1",
                    "source_title": "Procedure",
                    "source_uri": "kb://procedure",
                }
            ],
            insufficient_evidence=False,
            metrics=RAGMetrics(
                retrieval_ms=1,
                context_building_ms=1,
                generation_ms=2,
                end_to_end_ms=4,
                retrieved_evidence_count=1,
                included_evidence_count=1,
                evidence_token_count=20,
                context_truncated=False,
                top_k=2,
            ),
        )


def test_rag_endpoint_uses_authenticated_identity_and_returns_citations() -> None:
    app.dependency_overrides[get_rag_service] = lambda: SuccessfulRAG()
    try:
        response = client.post(
            "/api/v1/rag/ask",
            headers=auth_headers(client),
            json={"question": "What is the procedure?", "top_k": 2},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["citations"][0]["chunk_id"] == "chunk-1"


def test_rag_endpoint_requires_authentication() -> None:
    app.dependency_overrides[get_rag_service] = lambda: SuccessfulRAG()
    try:
        response = client.post(
            "/api/v1/rag/ask",
            json={"question": "What is the procedure?"},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 401


class FailingRAG:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def answer(self, **kwargs: object) -> RAGAnswer:
        raise self.error


def test_rag_endpoint_distinguishes_retrieval_and_generation_failures() -> None:
    for error, expected_status, expected_detail in [
        (
            DocumentRetrievalError("secret"),
            503,
            "Authorized document retrieval is unavailable",
        ),
        (LLMTimeoutError("secret"), 504, "The model request timed out"),
    ]:
        app.dependency_overrides[get_rag_service] = lambda error=error: FailingRAG(error)
        try:
            response = client.post(
                "/api/v1/rag/ask",
                headers=auth_headers(client),
                json={"question": "What is the procedure?"},
            )
        finally:
            app.dependency_overrides.clear()
        assert response.status_code == expected_status
        assert response.json() == {"detail": expected_detail}
        assert "secret" not in response.text
