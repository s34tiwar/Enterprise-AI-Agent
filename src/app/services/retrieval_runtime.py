"""Shared single-process retrieval runtime for Qdrant Local."""

from functools import lru_cache
from app.core.performance import single_init
from app.services.query_cache import QueryVectorCache

from app.core.config import get_settings
from app.services.embedding import SentenceTransformerEmbeddingService
from app.services.qdrant_store import QdrantVectorStore
from app.services.rag_retrieval import AuthorizedDocumentRetriever


@single_init
@lru_cache
def get_authorized_document_retriever() -> AuthorizedDocumentRetriever:
    settings = get_settings()
    embedder = SentenceTransformerEmbeddingService(settings)
    vector_store = QdrantVectorStore(
        settings.qdrant_path,
        collection_name=settings.qdrant_collection_name,
        dimension=embedder.dimension,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    return AuthorizedDocumentRetriever(
        embedder,
        vector_store,
        score_threshold=settings.rag_min_relevance_score,
        cache=QueryVectorCache(settings.query_cache_entries, settings.query_cache_ttl_seconds)
        if settings.query_cache_entries else None,
    )
