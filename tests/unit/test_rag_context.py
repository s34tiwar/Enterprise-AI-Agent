from app.models.retrieval import SemanticSearchResult
from app.services.rag_context import RAGContextBuilder


def result(
    chunk_id: str,
    content: str,
    *,
    document_id: str = "DOC-1",
    score: float = 0.9,
) -> SemanticSearchResult:
    return SemanticSearchResult(
        score=score,
        chunk_id=chunk_id,
        source_document_id=document_id,
        source_title="Test Policy",
        source_uri="kb://tenant/test",
        content=content,
        tenant_id="TENANT-001",
        version="1.0",
        chunk_index=0,
        page_number=2,
        section_path=["Claims", "Review"],
        source_reference="page:2",
    )


def test_context_builder_assigns_citations_and_deduplicates() -> None:
    builder = RAGContextBuilder(token_budget=500)

    outcome = builder.build(
        [
            result("chunk-a", "Required policy text."),
            result("chunk-a", "Required policy text."),
            result("chunk-b", "  Required   policy text. "),
            result("chunk-c", "Different evidence.", document_id="DOC-2"),
        ]
    )

    assert [item.citation_id for item in outcome.context.evidence] == ["E1", "E2"]
    assert [item.chunk_id for item in outcome.context.evidence] == [
        "chunk-a",
        "chunk-c",
    ]
    assert 'id="E1"' in outcome.context.rendered
    assert "section: Claims > Review" in outcome.context.rendered
    assert "page: 2" in outcome.context.rendered
    assert outcome.context.estimated_tokens <= 500


def test_context_builder_truncates_safely_and_handles_empty_results() -> None:
    builder = RAGContextBuilder(token_budget=100)

    truncated = builder.build([result("chunk-long", "word " * 1000)]).context
    empty = builder.build([]).context

    assert truncated.truncated is True
    assert len(truncated.evidence) == 1
    assert truncated.evidence[0].truncated is True
    assert truncated.estimated_tokens <= 105
    assert empty.evidence == []
    assert empty.rendered == ""
    assert empty.estimated_tokens == 0
