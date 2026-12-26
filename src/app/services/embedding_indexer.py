"""Synchronize Phase 3 chunks with any compatible vector index backend."""

import hashlib
import json
import time
from typing import Protocol

from app.models.document import StoredDocumentChunks
from app.models.retrieval import (
    ChunkEmbedding,
    IndexingStatistics,
    IndexingStatus,
)
from app.services.embedding import EmbeddingService


class VectorIndexBackend(Protocol):
    def document_fingerprints(
        self, tenant_id: str, document_id: str
    ) -> dict[str, str]: ...

    def upsert(self, records: list[ChunkEmbedding]) -> None: ...

    def delete_ids(self, chunk_ids: set[str]) -> None: ...

    def delete_document(self, tenant_id: str, document_id: str) -> int: ...


def embedding_record_fingerprint(
    chunk_json: dict[str, object],
    *,
    model_name: str,
    model_revision: str,
) -> str:
    payload = {
        "chunk": chunk_json,
        "embedding_model": model_name,
        "embedding_revision": model_revision,
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class EmbeddingIndexer:
    def __init__(
        self,
        embedding_service: EmbeddingService,
        backend: VectorIndexBackend,
    ) -> None:
        self.embedding_service = embedding_service
        self.backend = backend

    def sync_document(self, stored: StoredDocumentChunks) -> IndexingStatistics:
        started_at = time.perf_counter()
        metadata = stored.metadata
        existing = self.backend.document_fingerprints(
            metadata.tenant_id,
            metadata.document_id,
        )
        desired_fingerprints = {
            chunk.chunk_id: embedding_record_fingerprint(
                chunk.model_dump(mode="json"),
                model_name=self.embedding_service.model_name,
                model_revision=self.embedding_service.model_revision,
            )
            for chunk in stored.chunks
        }
        changed_chunks = [
            chunk
            for chunk in stored.chunks
            if existing.get(chunk.chunk_id) != desired_fingerprints[chunk.chunk_id]
        ]
        stale_ids = set(existing) - set(desired_fingerprints)

        if not changed_chunks and not stale_ids:
            return self._statistics(
                status=IndexingStatus.UNCHANGED,
                document_id=metadata.document_id,
                embedded=0,
                skipped=len(stored.chunks),
                deleted=0,
                started_at=started_at,
            )

        if changed_chunks:
            batch = self.embedding_service.embed_documents(
                [chunk.content for chunk in changed_chunks]
            )
            if len(batch.vectors) != len(changed_chunks):
                raise ValueError("embedding count does not match changed chunk count")
            records = [
                ChunkEmbedding(
                    chunk=chunk,
                    vector=vector,
                    embedding_model=self.embedding_service.model_name,
                    embedding_revision=self.embedding_service.model_revision,
                    vector_dimension=self.embedding_service.dimension,
                    record_fingerprint=desired_fingerprints[chunk.chunk_id],
                )
                for chunk, vector in zip(changed_chunks, batch.vectors, strict=True)
            ]
            self.backend.upsert(records)
        if stale_ids:
            self.backend.delete_ids(stale_ids)

        return self._statistics(
            status=IndexingStatus.CREATED if not existing else IndexingStatus.UPDATED,
            document_id=metadata.document_id,
            embedded=len(changed_chunks),
            skipped=len(stored.chunks) - len(changed_chunks),
            deleted=len(stale_ids),
            started_at=started_at,
        )

    def delete_document(self, tenant_id: str, document_id: str) -> IndexingStatistics:
        started_at = time.perf_counter()
        deleted = self.backend.delete_document(tenant_id, document_id)
        return self._statistics(
            status=IndexingStatus.DELETED if deleted else IndexingStatus.UNCHANGED,
            document_id=document_id,
            embedded=0,
            skipped=0,
            deleted=deleted,
            started_at=started_at,
        )

    @staticmethod
    def _statistics(
        *,
        status: IndexingStatus,
        document_id: str,
        embedded: int,
        skipped: int,
        deleted: int,
        started_at: float,
    ) -> IndexingStatistics:
        elapsed_ms = (time.perf_counter() - started_at) * 1000
        return IndexingStatistics(
            status=status,
            source_document_id=document_id,
            embedded_chunks=embedded,
            skipped_chunks=skipped,
            deleted_chunks=deleted,
            elapsed_ms=elapsed_ms,
            chunks_per_second=(
                embedded / (elapsed_ms / 1000) if elapsed_ms > 0 else 0
            ),
        )
