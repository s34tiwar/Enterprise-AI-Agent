from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.models.crm import UserRole
from app.models.document import (
    ChunkingConfig,
    ChunkingStrategy,
    DocumentChunk,
    DocumentType,
    EnterpriseDocument,
    SourceFormat,
    TrustedDocumentMetadata,
)


def valid_chunk(**overrides: object) -> DocumentChunk:
    values: dict[str, object] = {
        "chunk_id": "a" * 64,
        "source_document_id": "DOC-1001",
        "source_title": "Claims Procedure",
        "source_uri": "kb://tenant-001/doc-1001",
        "tenant_id": "TENANT-001",
        "allowed_roles": [UserRole.CLAIMS_MANAGER],
        "version": "1.0",
        "chunk_index": 0,
        "content": "Validated chunk content.",
        "content_hash": "b" * 64,
        "source_format": SourceFormat.TXT,
        "source_start_offset": 0,
        "source_end_offset": 24,
    }
    values.update(overrides)
    return DocumentChunk.model_validate(values)


def test_valid_document_chunk_is_accepted() -> None:
    chunk = valid_chunk()

    assert chunk.source_document_id == "DOC-1001"
    assert chunk.allowed_roles == [UserRole.CLAIMS_MANAGER]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("content", ""),
        ("allowed_roles", []),
        ("content_hash", "not-a-hash"),
        ("chunk_id", "short"),
        ("chunk_index", -1),
        ("page_number", 0),
    ],
)
def test_invalid_chunk_fields_are_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        valid_chunk(**{field: value})


def test_unknown_chunk_fields_and_duplicate_roles_are_rejected() -> None:
    with pytest.raises(ValidationError):
        valid_chunk(unexpected="value")
    with pytest.raises(ValidationError, match="duplicates"):
        valid_chunk(
            allowed_roles=[UserRole.CLAIMS_MANAGER, UserRole.CLAIMS_MANAGER]
        )


def test_chunking_overlap_must_be_smaller_than_size() -> None:
    with pytest.raises(ValidationError, match="smaller"):
        ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=100,
            chunk_overlap=100,
        )


def test_trusted_metadata_inherits_access_from_enterprise_document() -> None:
    document = EnterpriseDocument(
        document_id="DOC-1001",
        tenant_id="TENANT-001",
        title="Claims Procedure",
        document_type=DocumentType.PROCEDURE,
        content="Trusted synthetic procedure content that is longer than fifty characters.",
        source_uri="kb://tenant-001/doc-1001",
        version="1.0",
        effective_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 2, tzinfo=UTC),
        authorized_roles=[UserRole.CLAIMS_MANAGER],
        tags=["claims"],
    )

    metadata = TrustedDocumentMetadata.from_enterprise_document(document)

    assert metadata.allowed_roles == document.authorized_roles
    assert "content" not in type(metadata).model_fields
    assert document.content not in metadata.model_dump_json()
