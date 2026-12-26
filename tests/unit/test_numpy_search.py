from app.models.crm import UserRole
from app.models.document import DocumentChunk, SourceFormat
from app.models.retrieval import ChunkEmbedding, VerifiedRetrievalContext
from app.services.numpy_search import NumpyVectorIndex


def embedding(
    marker: str,
    vector: list[float],
    *,
    tenant_id: str = "TENANT-001",
    roles: list[UserRole] | None = None,
) -> ChunkEmbedding:
    chunk = DocumentChunk(
        chunk_id=marker * 64,
        source_document_id=f"DOC-{marker}",
        source_title=f"Document {marker}",
        source_uri=f"kb://{tenant_id.lower()}/doc-{marker}",
        tenant_id=tenant_id,
        allowed_roles=roles or [UserRole.CLAIMS_MANAGER],
        version="1.0",
        chunk_index=0,
        content=f"Content {marker}",
        content_hash=marker * 64,
        source_format=SourceFormat.TXT,
        source_start_offset=0,
        source_end_offset=9,
    )
    return ChunkEmbedding(
        chunk=chunk,
        vector=vector,
        embedding_model="fake",
        embedding_revision="1",
        vector_dimension=len(vector),
        record_fingerprint=marker * 64,
    )


def test_numpy_search_filters_before_scoring_and_supports_global_documents() -> None:
    index = NumpyVectorIndex(2)
    index.upsert(
        [
            embedding("a", [1, 0]),
            embedding("b", [1, 0], tenant_id="TENANT-002"),
            embedding(
                "c",
                [0.9, 0.1],
                roles=[UserRole.COMPLIANCE_OFFICER],
            ),
            embedding("d", [0.8, 0.2], tenant_id="GLOBAL"),
        ]
    )

    results = index.search(
        [1, 0],
        context=VerifiedRetrievalContext(
            tenant_id="TENANT-001",
            roles=[UserRole.CLAIMS_MANAGER],
        ),
        top_k=10,
    )

    assert [result.chunk_id for result in results] == ["a" * 64, "d" * 64]
    assert all(result.tenant_id in {"TENANT-001", "GLOBAL"} for result in results)


def test_numpy_search_empty_threshold_ties_and_deletion() -> None:
    index = NumpyVectorIndex(2)
    context = VerifiedRetrievalContext(
        tenant_id="TENANT-001", roles=[UserRole.CLAIMS_MANAGER]
    )
    assert index.search([1, 0], context=context, top_k=3) == []
    index.upsert([embedding("b", [1, 0]), embedding("a", [1, 0])])

    tied = index.search([1, 0], context=context, top_k=2)
    no_match = index.search(
        [0, 1], context=context, top_k=2, score_threshold=0.5
    )

    assert [result.chunk_id for result in tied] == ["a" * 64, "b" * 64]
    assert no_match == []
    assert index.delete_document("TENANT-001", "DOC-a") == 1
    assert set(index.document_fingerprints("TENANT-001", "DOC-a")) == set()
