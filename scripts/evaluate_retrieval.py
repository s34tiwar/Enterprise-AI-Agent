"""Index synthetic chunks and compare keyword, NumPy, and Qdrant retrieval."""

import json
import platform
import time
from pathlib import Path

from app.core.config import Settings
from app.evaluation.retrieval import (
    RetrievalEvaluationReport,
    load_retrieval_cases,
    score_retrieval_case,
)
from app.models.document import (
    ChunkingConfig,
    ChunkingStrategy,
    EnterpriseDocument,
    TrustedDocumentMetadata,
)
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_ingestion import DocumentIngestionService
from app.services.embedding import SentenceTransformerEmbeddingService
from app.services.embedding_indexer import EmbeddingIndexer
from app.services.keyword_search import KeywordSearchIndex
from app.services.numpy_search import NumpyVectorIndex
from app.services.qdrant_store import QdrantVectorStore

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS_PATH = PROJECT_ROOT / "data" / "documents" / "documents.json"
EVALUATION_PATH = PROJECT_ROOT / "data" / "evaluation" / "phase4_retrieval.json"


def evaluate_keyword(
    index: KeywordSearchIndex,
    cases: list,
    top_k: int,
) -> RetrievalEvaluationReport:
    results = []
    for case in cases:
        started_at = time.perf_counter()
        retrieved = index.search(case.question, context=case.context, top_k=top_k)
        latency_ms = (time.perf_counter() - started_at) * 1000
        results.append(
            score_retrieval_case(
                case,
                retrieved,
                top_k=top_k,
                latency_ms=latency_ms,
            )
        )
    return RetrievalEvaluationReport(backend="keyword", top_k=top_k, results=results)


def evaluate_semantic(
    backend_name: str,
    backend: object,
    embedder: SentenceTransformerEmbeddingService,
    cases: list,
    top_k: int,
) -> RetrievalEvaluationReport:
    results = []
    for case in cases:
        started_at = time.perf_counter()
        query_vector = embedder.embed_query(case.question)
        retrieved = backend.search(
            query_vector,
            context=case.context,
            top_k=top_k,
        )
        latency_ms = (time.perf_counter() - started_at) * 1000
        results.append(
            score_retrieval_case(
                case,
                retrieved,
                top_k=top_k,
                latency_ms=latency_ms,
            )
        )
    return RetrievalEvaluationReport(
        backend=backend_name,
        top_k=top_k,
        results=results,
    )


def main() -> None:
    settings = Settings()
    raw_documents = json.loads(DOCUMENTS_PATH.read_text(encoding="utf-8"))
    documents = [
        EnterpriseDocument.model_validate(document) for document in raw_documents
    ]
    chunk_repository = DocumentChunkRepository(PROJECT_ROOT / settings.ingestion_chunk_directory)
    ingestion = DocumentIngestionService(chunk_repository, settings)
    chunking = ChunkingConfig(
        strategy=ChunkingStrategy.RECURSIVE,
        chunk_size=250,
        chunk_overlap=40,
    )
    stored_documents = []
    for document in documents:
        ingestion.ingest_document(
            metadata=TrustedDocumentMetadata.from_enterprise_document(document),
            filename=f"{document.document_id}.txt",
            content=document.content.encode("utf-8"),
            chunking=chunking,
        )
        stored = chunk_repository.load(document.tenant_id, document.document_id)
        if stored is not None:
            stored_documents.append(stored)

    embedder = SentenceTransformerEmbeddingService(settings)
    numpy_index = NumpyVectorIndex(
        embedder.dimension,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    qdrant_path = settings.qdrant_path
    if not qdrant_path.is_absolute():
        qdrant_path = PROJECT_ROOT / qdrant_path
    qdrant_index = QdrantVectorStore(
        qdrant_path,
        collection_name=settings.qdrant_collection_name,
        dimension=embedder.dimension,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    keyword_index = KeywordSearchIndex(
        global_tenant_id=settings.retrieval_global_tenant_id
    )
    numpy_indexer = EmbeddingIndexer(embedder, numpy_index)
    qdrant_indexer = EmbeddingIndexer(embedder, qdrant_index)
    numpy_stats = []
    qdrant_stats = []
    for stored in stored_documents:
        keyword_index.upsert(stored.chunks)
        numpy_stats.append(numpy_indexer.sync_document(stored))
        qdrant_stats.append(qdrant_indexer.sync_document(stored))

    cases = load_retrieval_cases(EVALUATION_PATH)
    top_k = 3
    reports = [
        evaluate_keyword(keyword_index, cases, top_k),
        evaluate_semantic("numpy", numpy_index, embedder, cases, top_k),
        evaluate_semantic("qdrant", qdrant_index, embedder, cases, top_k),
    ]
    report = {
        "configuration": {
            "embedding_model": embedder.model_name,
            "embedding_revision": embedder.model_revision,
            "sentence_transformers_version": embedder.library_version,
            "vector_dimension": embedder.dimension,
            "chunk_strategy": chunking.strategy,
            "chunk_size": chunking.chunk_size,
            "chunk_overlap": chunking.chunk_overlap,
            "top_k": top_k,
            "test_set": str(EVALUATION_PATH.relative_to(PROJECT_ROOT)),
            "hardware": {
                "machine": platform.machine(),
                "processor": platform.processor() or "Apple Silicon",
                "system": platform.system(),
            },
        },
        "indexing": {
            "numpy": [stat.model_dump(mode="json") for stat in numpy_stats],
            "qdrant": [stat.model_dump(mode="json") for stat in qdrant_stats],
            "qdrant_points": qdrant_index.count(),
        },
        "retrieval": [report.model_dump(mode="json") for report in reports],
        "failure_analysis": {
            report.backend: report.failed_case_ids for report in reports
        },
    }
    print(json.dumps(report, indent=2))
    qdrant_index.close()


if __name__ == "__main__":
    main()
