from app.models.crm import UserRole
from app.models.document import DocumentChunk, SourceFormat
from app.models.retrieval import VerifiedRetrievalContext
from app.services.keyword_search import KeywordSearchIndex


def chunk(marker: str, content: str, tenant: str) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=marker * 64,
        source_document_id=f"DOC-{marker}",
        source_title=f"Document {marker}",
        source_uri=f"kb://{tenant}/{marker}",
        tenant_id=tenant,
        allowed_roles=[UserRole.CLAIMS_MANAGER],
        version="1.0",
        chunk_index=0,
        content=content,
        content_hash=marker * 64,
        source_format=SourceFormat.TXT,
        source_start_offset=0,
        source_end_offset=len(content),
    )


def test_keyword_search_ranks_overlap_and_filters_tenants() -> None:
    index = KeywordSearchIndex()
    index.upsert(
        [
            chunk("a", "attending physician statement missing", "TENANT-001"),
            chunk("b", "attending physician statement missing", "TENANT-002"),
            chunk("c", "unrelated payment procedure", "TENANT-001"),
        ]
    )
    context = VerifiedRetrievalContext(
        tenant_id="TENANT-001", roles=[UserRole.CLAIMS_MANAGER]
    )

    results = index.search(
        "missing physician statement",
        context=context,
        top_k=3,
    )

    assert [result.chunk_id for result in results] == ["a" * 64]
    assert index.search("no lexical match", context=context, top_k=3) == []
