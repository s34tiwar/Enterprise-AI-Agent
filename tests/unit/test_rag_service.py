from app.core.config import Settings
from app.models.rag import GroundedGeneration
from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext
from app.services.rag import RAGService
from app.services.rag_context import RAGContextBuilder
from app.services.rag_generation import GenerationOutcome
from app.services.rag_retrieval import RetrievalOutcome


class FakeRetriever:
    def __init__(self, results: list[SemanticSearchResult]) -> None:
        self.results = results
        self.context: VerifiedRetrievalContext | None = None

    def retrieve(self, question: str, *, context: VerifiedRetrievalContext, top_k: int) -> RetrievalOutcome:
        self.context = context
        return RetrievalOutcome(results=self.results[:top_k], duration_ms=2)


class FakeGenerator:
    def generate(self, question: str, context: object) -> GenerationOutcome:
        return GenerationOutcome(
            generation=GroundedGeneration(
                answer="Use the documented procedure.",
                citation_ids=["E1"],
                insufficient_evidence=False,
            ),
            metrics=None,
            duration_ms=3,
        )


def evidence() -> SemanticSearchResult:
    return SemanticSearchResult(
        score=0.95,
        chunk_id="chunk-1",
        source_document_id="DOC-1",
        source_title="Procedure",
        source_uri="kb://tenant/procedure",
        content="Use the documented procedure.",
        tenant_id="TENANT-001",
        version="1",
        chunk_index=0,
    )


def test_rag_service_returns_verified_citations_and_stage_metrics() -> None:
    retriever = FakeRetriever([evidence()])
    service = RAGService(
        retriever=retriever,  # type: ignore[arg-type]
        context_builder=RAGContextBuilder(500),
        generator=FakeGenerator(),
        settings=Settings(_env_file=None),
    )
    verified = VerifiedRetrievalContext(
        tenant_id="TENANT-001",
        roles=["claims_manager"],
    )

    answer = service.answer(question="What should I do?", context=verified, top_k=1)

    assert answer.citations[0].chunk_id == "chunk-1"
    assert answer.citations[0].source_document_id == "DOC-1"
    assert answer.metrics.retrieval_ms == 2
    assert answer.metrics.generation_ms == 3
    assert answer.metrics.included_evidence_count == 1
    assert retriever.context == verified
