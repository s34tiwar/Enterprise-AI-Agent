import json

import pytest

from app.core.config import Settings
from app.models.crm import UserRole
from app.models.document import (
    ChunkingConfig,
    ChunkingStrategy,
    IngestionStatus,
    TrustedDocumentMetadata,
)
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_errors import MalformedDocumentError
from app.services.document_ingestion import DocumentIngestionService


def metadata(
    *,
    tenant_id: str = "TENANT-001",
    document_id: str = "DOC-INGEST-1",
    roles: list[UserRole] | None = None,
    version: str = "1.0",
) -> TrustedDocumentMetadata:
    return TrustedDocumentMetadata(
        document_id=document_id,
        tenant_id=tenant_id,
        title="Synthetic Claims Procedure",
        version=version,
        allowed_roles=roles or [UserRole.CLAIMS_MANAGER],
        source_uri=f"kb://{tenant_id.lower()}/{document_id.lower()}",
    )


def service(tmp_path: object) -> tuple[DocumentIngestionService, DocumentChunkRepository]:
    repository = DocumentChunkRepository(tmp_path)
    settings = Settings(
        _env_file=None,
        ingestion_max_file_bytes=10_000,
        ingestion_default_chunk_size=80,
        ingestion_default_chunk_overlap=10,
    )
    return DocumentIngestionService(repository, settings), repository


def fixed_config() -> ChunkingConfig:
    return ChunkingConfig(
        strategy=ChunkingStrategy.FIXED,
        chunk_size=40,
        chunk_overlap=5,
    )


def test_ingestion_persists_chunks_with_trusted_metadata(tmp_path: object) -> None:
    ingestion, repository = service(tmp_path)
    trusted = metadata()

    result = ingestion.ingest_document(
        metadata=trusted,
        filename="procedure.txt",
        content=("Claims procedure paragraph. " * 8).encode(),
        chunking=fixed_config(),
    )

    assert result.status is IngestionStatus.CREATED
    assert result.statistics is not None
    assert result.statistics.chunk_count == len(result.chunks)
    assert all(chunk.tenant_id == trusted.tenant_id for chunk in result.chunks)
    assert all(chunk.allowed_roles == trusted.allowed_roles for chunk in result.chunks)
    assert repository.get_chunks(
        trusted.tenant_id,
        trusted.document_id,
        UserRole.CLAIMS_MANAGER,
    ) == result.chunks
    assert repository.get_chunks(
        trusted.tenant_id,
        trusted.document_id,
        UserRole.CUSTOMER_SERVICE,
    ) == []


def test_identical_reingestion_is_idempotent_and_line_endings_normalize(
    tmp_path: object,
) -> None:
    ingestion, _ = service(tmp_path)
    trusted = metadata()
    first = ingestion.ingest_document(
        metadata=trusted,
        filename="procedure.txt",
        content=b"First paragraph.\r\n\r\nSecond paragraph.",
        chunking=fixed_config(),
    )
    second = ingestion.ingest_document(
        metadata=trusted,
        filename="procedure.txt",
        content=b"First paragraph.\n\nSecond paragraph.",
        chunking=fixed_config(),
    )

    assert first.status is IngestionStatus.CREATED
    assert second.status is IngestionStatus.UNCHANGED
    assert [chunk.chunk_id for chunk in first.chunks] == [
        chunk.chunk_id for chunk in second.chunks
    ]


def test_changed_document_replaces_stale_chunks(tmp_path: object) -> None:
    ingestion, repository = service(tmp_path)
    trusted = metadata()
    first = ingestion.ingest_document(
        metadata=trusted,
        filename="procedure.txt",
        content=("Old procedure content. " * 10).encode(),
        chunking=fixed_config(),
    )
    updated = ingestion.ingest_document(
        metadata=trusted,
        filename="procedure.txt",
        content=("Completely revised instructions. " * 4).encode(),
        chunking=fixed_config(),
    )

    persisted = repository.load(trusted.tenant_id, trusted.document_id)
    assert updated.status is IngestionStatus.UPDATED
    assert persisted is not None
    assert persisted.chunks == updated.chunks
    assert not ({chunk.chunk_id for chunk in first.chunks} & {
        chunk.chunk_id for chunk in persisted.chunks
    })


def test_failed_reingestion_preserves_last_valid_chunks(tmp_path: object) -> None:
    ingestion, repository = service(tmp_path)
    trusted = metadata()
    valid = ingestion.ingest_document(
        metadata=trusted,
        filename="procedure.json",
        content=json.dumps(
            {
                "tenant_id": "ATTACKER-TENANT",
                "allowed_roles": ["compliance_officer"],
                "content": "Valid procedure text",
            }
        ).encode(),
        chunking=fixed_config(),
    )

    with pytest.raises(MalformedDocumentError):
        ingestion.ingest_document(
            metadata=trusted,
            filename="procedure.json",
            content=b"{not valid json",
            chunking=fixed_config(),
        )

    persisted = repository.load(trusted.tenant_id, trusted.document_id)
    assert persisted is not None
    assert persisted.document_content_hash == valid.document_content_hash
    assert persisted.chunks == valid.chunks
    assert all(chunk.tenant_id == "TENANT-001" for chunk in persisted.chunks)
    assert all(
        chunk.allowed_roles == [UserRole.CLAIMS_MANAGER]
        for chunk in persisted.chunks
    )


def test_same_document_id_is_isolated_between_tenants(tmp_path: object) -> None:
    ingestion, repository = service(tmp_path)
    tenant_one = metadata(tenant_id="TENANT-001")
    tenant_two = metadata(
        tenant_id="TENANT-002",
        roles=[UserRole.COMPLIANCE_OFFICER],
    )
    ingestion.ingest_document(
        metadata=tenant_one,
        filename="policy.txt",
        content=b"Tenant one private policy content.",
        chunking=fixed_config(),
    )
    ingestion.ingest_document(
        metadata=tenant_two,
        filename="policy.txt",
        content=b"Tenant two private policy content.",
        chunking=fixed_config(),
    )

    tenant_one_chunks = repository.get_chunks(
        "TENANT-001", "DOC-INGEST-1", UserRole.CLAIMS_MANAGER
    )
    tenant_two_chunks = repository.get_chunks(
        "TENANT-002", "DOC-INGEST-1", UserRole.COMPLIANCE_OFFICER
    )
    assert "Tenant one" in tenant_one_chunks[0].content
    assert "Tenant two" in tenant_two_chunks[0].content
    assert repository.get_chunks(
        "TENANT-001", "DOC-INGEST-1", UserRole.COMPLIANCE_OFFICER
    ) == []
    assert len(repository.list_documents("TENANT-001", UserRole.CLAIMS_MANAGER)) == 1
    assert repository.list_documents(
        "TENANT-001", UserRole.COMPLIANCE_OFFICER
    ) == []


def test_new_version_replaces_chunks_and_changes_stable_ids(tmp_path: object) -> None:
    ingestion, repository = service(tmp_path)
    version_one = metadata(version="1.0")
    version_two = metadata(version="2.0")
    first = ingestion.ingest_document(
        metadata=version_one,
        filename="policy.txt",
        content=b"The same synthetic policy content remains here.",
        chunking=fixed_config(),
    )
    second = ingestion.ingest_document(
        metadata=version_two,
        filename="policy.txt",
        content=b"The same synthetic policy content remains here.",
        chunking=fixed_config(),
    )

    stored = repository.load(version_two.tenant_id, version_two.document_id)
    assert second.status is IngestionStatus.UPDATED
    assert stored is not None
    assert stored.metadata.version == "2.0"
    assert {chunk.chunk_id for chunk in first.chunks}.isdisjoint(
        {chunk.chunk_id for chunk in second.chunks}
    )


def test_deletion_is_safe_and_idempotent(tmp_path: object) -> None:
    ingestion, repository = service(tmp_path)
    trusted = metadata()
    ingestion.ingest_document(
        metadata=trusted,
        filename="policy.txt",
        content=b"Synthetic policy content for deletion.",
        chunking=fixed_config(),
    )

    deleted = ingestion.delete_document(trusted)
    repeated = ingestion.delete_document(trusted)

    assert deleted.status is IngestionStatus.DELETED
    assert repeated.status is IngestionStatus.UNCHANGED
    assert repository.load(trusted.tenant_id, trusted.document_id) is None


def test_statistics_compare_fixed_and_recursive_strategies(tmp_path: object) -> None:
    ingestion, _ = service(tmp_path)
    content = (
        b"First paragraph contains several useful words.\n\n"
        b"Second paragraph contains another useful explanation."
    )
    fixed = ingestion.ingest_document(
        metadata=metadata(document_id="DOC-FIXED"),
        filename="guide.md",
        content=content,
        chunking=ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=55,
            chunk_overlap=5,
        ),
    )
    recursive = ingestion.ingest_document(
        metadata=metadata(document_id="DOC-RECURSIVE"),
        filename="guide.md",
        content=content,
        chunking=ChunkingConfig(
            strategy=ChunkingStrategy.RECURSIVE,
            chunk_size=55,
            chunk_overlap=5,
        ),
    )

    assert fixed.statistics is not None
    assert recursive.statistics is not None
    assert [chunk.content for chunk in fixed.chunks] != [
        chunk.content for chunk in recursive.chunks
    ]
    assert fixed.statistics.maximum_chunk_characters <= 55
    assert recursive.statistics.maximum_chunk_characters <= 55
