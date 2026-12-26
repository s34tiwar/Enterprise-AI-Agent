import hashlib
import math
from pathlib import Path

from app.core.config import Settings
from app.models.crm import UserRole
from app.models.document import (
    ChunkingConfig,
    ChunkingStrategy,
    DocumentChunk,
    SourceFormat,
    TrustedDocumentMetadata,
)
from app.models.retrieval import (
    ChunkEmbedding,
    EmbeddingBatch,
    EmbeddingBatchStatistics,
    IndexingStatus,
    VerifiedRetrievalContext,
)
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_ingestion import DocumentIngestionService
from app.services.embedding_indexer import EmbeddingIndexer
from app.services.numpy_search import NumpyVectorIndex
from app.services.qdrant_store import QdrantVectorStore


class FakeEmbeddingService:
    model_name = "fake-embedding-model"
    model_revision = "test-1"
    dimension = 2

    def __init__(self) -> None:
        self.embedded_texts = 0

    @staticmethod
    def _vector(text: str) -> list[float]:
        first = (sum(text.encode()) % 97) + 1
        second = (len(text) % 31) + 1
        norm = math.sqrt(first * first + second * second)
        return [first / norm, second / norm]

    def embed_documents(self, texts: list[str]) -> EmbeddingBatch:
        self.embedded_texts += len(texts)
        return EmbeddingBatch(
            vectors=[self._vector(text) for text in texts],
            statistics=EmbeddingBatchStatistics(
                embedding_model=self.model_name,
                embedding_revision=self.model_revision,
                vector_dimension=self.dimension,
                text_count=len(texts),
                elapsed_ms=1,
                texts_per_second=float(len(texts)),
            ),
        )

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def metadata() -> TrustedDocumentMetadata:
    return TrustedDocumentMetadata(
        document_id="DOC-INDEX-1",
        tenant_id="TENANT-001",
        title="Index Test",
        version="1.0",
        allowed_roles=[UserRole.CLAIMS_MANAGER],
        source_uri="kb://tenant-001/index-test",
    )


def ingestion_service(path: Path) -> tuple[DocumentIngestionService, DocumentChunkRepository]:
    repository = DocumentChunkRepository(path)
    settings = Settings(
        _env_file=None,
        ingestion_max_file_bytes=10_000,
        ingestion_default_chunk_size=35,
        ingestion_default_chunk_overlap=5,
    )
    return DocumentIngestionService(repository, settings), repository


def test_indexer_skips_unchanged_reembeds_changes_and_deletes(tmp_path: Path) -> None:
    ingestion, chunks = ingestion_service(tmp_path / "chunks")
    stored_result = ingestion.ingest_document(
        metadata=metadata(),
        filename="policy.txt",
        content=("Original policy information. " * 5).encode(),
        chunking=ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=35,
            chunk_overlap=5,
        ),
    )
    stored = chunks.load("TENANT-001", "DOC-INDEX-1")
    assert stored is not None
    embedder = FakeEmbeddingService()
    backend = NumpyVectorIndex(embedder.dimension)
    indexer = EmbeddingIndexer(embedder, backend)

    created = indexer.sync_document(stored)
    embedded_after_create = embedder.embedded_texts
    unchanged = indexer.sync_document(stored)
    updated_result = ingestion.ingest_document(
        metadata=metadata(),
        filename="policy.txt",
        content=b"A completely revised and shorter policy.",
        chunking=ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=35,
            chunk_overlap=5,
        ),
    )
    updated_stored = chunks.load("TENANT-001", "DOC-INDEX-1")
    assert updated_stored is not None
    updated = indexer.sync_document(updated_stored)
    deleted = indexer.delete_document("TENANT-001", "DOC-INDEX-1")

    assert stored_result.chunks
    assert updated_result.chunks
    assert created.status is IndexingStatus.CREATED
    assert created.embedded_chunks == len(stored.chunks)
    assert unchanged.status is IndexingStatus.UNCHANGED
    assert unchanged.skipped_chunks == len(stored.chunks)
    assert embedder.embedded_texts > embedded_after_create
    assert updated.status is IndexingStatus.UPDATED
    assert updated.deleted_chunks > 0
    assert deleted.status is IndexingStatus.DELETED
    assert backend.document_fingerprints("TENANT-001", "DOC-INDEX-1") == {}


def chunk_embedding(
    label: str,
    vector: list[float],
    *,
    tenant_id: str,
    roles: list[UserRole],
) -> ChunkEmbedding:
    chunk_id = hashlib.sha256(label.encode()).hexdigest()
    content_hash = hashlib.sha256(f"content:{label}".encode()).hexdigest()
    chunk = DocumentChunk(
        chunk_id=chunk_id,
        source_document_id=f"DOC-{label}",
        source_title=f"Document {label}",
        source_uri=f"kb://{tenant_id.lower()}/{label}",
        tenant_id=tenant_id,
        allowed_roles=roles,
        version="1.0",
        chunk_index=0,
        content=f"Content for {label}",
        content_hash=content_hash,
        source_format=SourceFormat.TXT,
        source_start_offset=0,
        source_end_offset=len(f"Content for {label}"),
    )
    return ChunkEmbedding(
        chunk=chunk,
        vector=vector,
        embedding_model="fake",
        embedding_revision="1",
        vector_dimension=2,
        record_fingerprint=hashlib.sha256(f"record:{label}".encode()).hexdigest(),
    )


def test_qdrant_persists_and_filters_tenant_role_and_global_documents(
    tmp_path: Path,
) -> None:
    qdrant_path = tmp_path / "qdrant"
    store = QdrantVectorStore(
        qdrant_path,
        collection_name="chunks",
        dimension=2,
    )
    records = [
        chunk_embedding(
            "own", [1, 0], tenant_id="TENANT-001", roles=[UserRole.CLAIMS_MANAGER]
        ),
        chunk_embedding(
            "other", [1, 0], tenant_id="TENANT-002", roles=[UserRole.CLAIMS_MANAGER]
        ),
        chunk_embedding(
            "restricted",
            [1, 0],
            tenant_id="TENANT-001",
            roles=[UserRole.COMPLIANCE_OFFICER],
        ),
        chunk_embedding(
            "global", [0.8, 0.2], tenant_id="GLOBAL", roles=[UserRole.CLAIMS_MANAGER]
        ),
    ]
    store.upsert(records)
    store.close()

    restarted = QdrantVectorStore(
        qdrant_path,
        collection_name="chunks",
        dimension=2,
    )
    results = restarted.search(
        [1, 0],
        context=VerifiedRetrievalContext(
            tenant_id="TENANT-001",
            roles=[UserRole.CLAIMS_MANAGER],
        ),
        top_k=10,
    )

    assert restarted.count() == 4
    assert {result.source_document_id for result in results} == {
        "DOC-own",
        "DOC-global",
    }
    assert all(result.tenant_id in {"TENANT-001", "GLOBAL"} for result in results)
    assert restarted.delete_document("TENANT-001", "DOC-own") == 1
    assert restarted.count() == 3
    restarted.close()


def test_qdrant_indexer_update_delete_and_restart_consistency(tmp_path: Path) -> None:
    ingestion, chunks = ingestion_service(tmp_path / "chunks")
    ingestion.ingest_document(
        metadata=metadata(),
        filename="policy.txt",
        content=("Persistent vector content. " * 4).encode(),
    )
    stored = chunks.load("TENANT-001", "DOC-INDEX-1")
    assert stored is not None
    embedder = FakeEmbeddingService()
    qdrant_path = tmp_path / "persistent-qdrant"
    store = QdrantVectorStore(
        qdrant_path,
        collection_name="chunks",
        dimension=embedder.dimension,
    )
    indexer = EmbeddingIndexer(embedder, store)
    first = indexer.sync_document(stored)
    second = indexer.sync_document(stored)
    expected_count = len(stored.chunks)
    store.close()

    restarted = QdrantVectorStore(
        qdrant_path,
        collection_name="chunks",
        dimension=embedder.dimension,
    )
    restarted_indexer = EmbeddingIndexer(embedder, restarted)
    assert restarted.count() == expected_count
    deleted = restarted_indexer.delete_document("TENANT-001", "DOC-INDEX-1")
    assert first.status is IndexingStatus.CREATED
    assert second.status is IndexingStatus.UNCHANGED
    assert deleted.deleted_chunks == expected_count
    assert restarted.count() == 0
    restarted.close()
