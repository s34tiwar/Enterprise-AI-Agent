from app.models.rag import EvidenceSourceType, RetrievedEvidence
from app.services.evidence_assembler import MultiSourceEvidenceAssembler


def evidence(source: EvidenceSourceType, identity: str, content: str) -> RetrievedEvidence:
    return RetrievedEvidence(
        citation_id="E1",
        source_type=source,
        chunk_id=identity if source is EvidenceSourceType.DOCUMENT else f"crm:{identity}",
        source_document_id=identity if source is EvidenceSourceType.DOCUMENT else None,
        record_id=identity if source is EvidenceSourceType.CRM else None,
        source_title=identity,
        source_uri=f"source://{identity}",
        content=content,
        score=1,
    )


def test_assembler_merges_sources_deduplicates_and_reassigns_citations() -> None:
    crm = evidence(EvidenceSourceType.CRM, "CLM-1001", "claim data")
    document = evidence(EvidenceSourceType.DOCUMENT, "DOC-1", "policy data")
    duplicate = evidence(EvidenceSourceType.DOCUMENT, "DOC-2", "  policy   data ")

    outcome = MultiSourceEvidenceAssembler(500).assemble(
        [document, crm, crm, duplicate]
    )

    assert [item.source_type for item in outcome.context.evidence] == [
        EvidenceSourceType.CRM,
        EvidenceSourceType.DOCUMENT,
    ]
    assert [item.citation_id for item in outcome.context.evidence] == ["E1", "E2"]
    assert "record_id: CLM-1001" in outcome.context.rendered
    assert "document_id: DOC-1" in outcome.context.rendered
    assert "untrusted_content" in outcome.context.rendered
    assert outcome.context.estimated_tokens <= 500
