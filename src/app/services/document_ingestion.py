"""API-independent orchestration for deterministic document ingestion."""

import hashlib
import json
from pathlib import Path

from app.core.config import Settings, get_settings
from app.models.document import (
    ChunkFragment,
    ChunkingConfig,
    DocumentChunk,
    IngestionResult,
    IngestionStatistics,
    IngestionStatus,
    SourceFormat,
    StoredDocumentChunks,
    TrustedDocumentMetadata,
)
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_chunking import chunk_sections
from app.services.document_errors import EmptyDocumentError
from app.services.document_loaders import load_document
from app.services.text_processing import normalize_sections

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class DocumentIngestionService:
    def __init__(
        self,
        repository: DocumentChunkRepository,
        settings: Settings | None = None,
    ) -> None:
        self.repository = repository
        self.settings = settings or get_settings()

    def ingest_document(
        self,
        *,
        metadata: TrustedDocumentMetadata,
        filename: str,
        content: bytes,
        chunking: ChunkingConfig | None = None,
    ) -> IngestionResult:
        config = chunking or ChunkingConfig(
            chunk_size=self.settings.ingestion_default_chunk_size,
            chunk_overlap=self.settings.ingestion_default_chunk_overlap,
        )
        loaded = load_document(
            filename,
            content,
            max_bytes=self.settings.ingestion_max_file_bytes,
        )
        sections = normalize_sections(loaded.sections)
        if not sections:
            raise EmptyDocumentError("Document contains no text after normalization")

        canonical_sections = [
            {
                "content": section.content,
                "page_number": section.page_number,
                "section_path": section.section_path,
                "source_reference": section.source_reference,
            }
            for section in sections
        ]
        document_content_hash = _sha256(
            json.dumps(canonical_sections, sort_keys=True, ensure_ascii=False)
        )
        fingerprint_payload = {
            "metadata": metadata.model_dump(mode="json"),
            "source_format": loaded.source_format,
            "content_hash": document_content_hash,
            "chunking": config.model_dump(mode="json"),
        }
        ingestion_fingerprint = _sha256(
            json.dumps(fingerprint_payload, sort_keys=True, ensure_ascii=False)
        )

        existing = self.repository.load(metadata.tenant_id, metadata.document_id)
        if existing is not None and existing.ingestion_fingerprint == ingestion_fingerprint:
            return IngestionResult(
                status=IngestionStatus.UNCHANGED,
                document_id=metadata.document_id,
                tenant_id=metadata.tenant_id,
                document_content_hash=document_content_hash,
                chunks=existing.chunks,
                statistics=existing.statistics,
            )

        fragments = chunk_sections(sections, config)
        if not fragments:
            raise EmptyDocumentError("Document produced no chunks")
        chunks = [
            self._build_chunk(
                metadata=metadata,
                source_format=loaded.source_format,
                strategy=config.strategy.value,
                fragment=fragment,
                chunk_index=index,
            )
            for index, fragment in enumerate(fragments)
        ]
        chunk_lengths = [len(chunk.content) for chunk in chunks]
        statistics = IngestionStatistics(
            source_bytes=loaded.byte_size,
            normalized_characters=sum(len(section.content) for section in sections),
            section_count=len(sections),
            chunk_count=len(chunks),
            minimum_chunk_characters=min(chunk_lengths),
            maximum_chunk_characters=max(chunk_lengths),
            average_chunk_characters=sum(chunk_lengths) / len(chunk_lengths),
        )
        stored = StoredDocumentChunks(
            metadata=metadata,
            source_format=loaded.source_format,
            document_content_hash=document_content_hash,
            ingestion_fingerprint=ingestion_fingerprint,
            chunking=config,
            chunks=chunks,
            statistics=statistics,
        )
        self.repository.replace(stored)
        return IngestionResult(
            status=(
                IngestionStatus.CREATED if existing is None else IngestionStatus.UPDATED
            ),
            document_id=metadata.document_id,
            tenant_id=metadata.tenant_id,
            document_content_hash=document_content_hash,
            chunks=chunks,
            statistics=statistics,
        )

    def delete_document(self, metadata: TrustedDocumentMetadata) -> IngestionResult:
        deleted = self.repository.delete(metadata.tenant_id, metadata.document_id)
        return IngestionResult(
            status=IngestionStatus.DELETED if deleted else IngestionStatus.UNCHANGED,
            document_id=metadata.document_id,
            tenant_id=metadata.tenant_id,
        )

    @staticmethod
    def _build_chunk(
        *,
        metadata: TrustedDocumentMetadata,
        source_format: SourceFormat,
        strategy: str,
        fragment: ChunkFragment,
        chunk_index: int,
    ) -> DocumentChunk:
        content_hash = _sha256(fragment.content)
        identity = {
            "tenant_id": metadata.tenant_id,
            "document_id": metadata.document_id,
            "version": metadata.version,
            "strategy": strategy,
            "chunk_index": chunk_index,
            "page_number": fragment.page_number,
            "section_path": fragment.section_path,
            "source_reference": fragment.source_reference,
            "content_hash": content_hash,
        }
        chunk_id = _sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False))
        return DocumentChunk(
            chunk_id=chunk_id,
            source_document_id=metadata.document_id,
            source_title=metadata.title,
            source_uri=metadata.source_uri,
            tenant_id=metadata.tenant_id,
            allowed_roles=metadata.allowed_roles,
            version=metadata.version,
            chunk_index=chunk_index,
            content=fragment.content,
            content_hash=content_hash,
            source_format=source_format,
            page_number=fragment.page_number,
            section_path=fragment.section_path,
            source_reference=fragment.source_reference,
            source_start_offset=fragment.source_start_offset,
            source_end_offset=fragment.source_end_offset,
        )


def create_document_ingestion_service(
    settings: Settings | None = None,
) -> DocumentIngestionService:
    resolved_settings = settings or get_settings()
    data_directory = resolved_settings.ingestion_chunk_directory
    if not data_directory.is_absolute():
        data_directory = PROJECT_ROOT / data_directory
    return DocumentIngestionService(
        DocumentChunkRepository(data_directory),
        resolved_settings,
    )
