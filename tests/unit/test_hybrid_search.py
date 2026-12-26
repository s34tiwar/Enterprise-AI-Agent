import hashlib
from types import SimpleNamespace

from app.models.crm import UserRole
from app.models.document import DocumentChunk, SourceFormat
from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext
from app.services.hybrid_search import AuthorizedHybridSearch, normalize_lexical_query, reciprocal_rank_fusion
from app.services.rag_retrieval import RetrievalOutcome


def result(chunk_id: str, score: float) -> SemanticSearchResult:
    return SemanticSearchResult(
        score=score,
        chunk_id=chunk_id,
        source_document_id=f"DOC-{chunk_id}",
        source_title=chunk_id,
        source_uri=f"kb://{chunk_id}",
        content=f"content {chunk_id}",
        tenant_id="TENANT-001",
        version="1.0",
        chunk_index=0,
    )


def test_rrf_fuses_rankings_deduplicates_and_breaks_ties_deterministically() -> None:
    fused = reciprocal_rank_fusion(
        [
            [result("a", 0.9), result("b", 0.8)],
            [result("b", 0.7), result("a", 0.6), result("c", 0.5)],
        ],
        rrf_k=60,
    )

    assert [item.result.chunk_id for item in fused] == ["a", "b", "c"]
    assert fused[0].semantic_rank == 1
    assert fused[0].keyword_rank == 2
    assert fused[1].semantic_score == 0.8
    assert len({item.result.chunk_id for item in fused}) == 3


def test_lexical_normalization_preserves_and_expands_exact_identifiers() -> None:
    normalized = normalize_lexical_query("status   of CLM-1001")
    assert "CLM-1001" in normalized
    assert "CLM 1001" in normalized


class EmptySemantic:
    def retrieve(self, *args: object, **kwargs: object) -> RetrievalOutcome:
        return RetrievalOutcome(results=[], duration_ms=0)


class OneDocumentRepository:
    def __init__(self) -> None:
        content = "Vacation policy reference DOC-1001"
        self.chunk = DocumentChunk(
            chunk_id=hashlib.sha256(b"chunk").hexdigest(),
            source_document_id="DOC-1001",
            source_title="Policy",
            source_uri="kb://policy",
            tenant_id="TENANT-001",
            allowed_roles=[UserRole.CLAIMS_MANAGER],
            version="1.0",
            chunk_index=0,
            content=content,
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
            source_format=SourceFormat.TXT,
            source_start_offset=0,
            source_end_offset=len(content),
        )

    def list_documents(self, tenant_id: str, role: UserRole) -> list[object]:
        return [SimpleNamespace(chunks=[self.chunk])] if tenant_id == "TENANT-001" else []


def test_hybrid_requires_semantic_gate_except_for_exact_identifiers() -> None:
    search = AuthorizedHybridSearch(EmptySemantic(), OneDocumentRepository())  # type: ignore[arg-type]
    context = VerifiedRetrievalContext(
        tenant_id="TENANT-001", roles=[UserRole.CLAIMS_MANAGER]
    )

    natural_language = search.search("vacation policy", context=context)
    exact_identifier = search.search("find DOC-1001", context=context)

    assert natural_language.candidates == []
    assert [item.result.source_document_id for item in exact_identifier.candidates] == [
        "DOC-1001"
    ]
