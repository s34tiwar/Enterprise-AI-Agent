"""Authorized adapter between text questions and Phase 4 vector retrieval."""

import time
from app.core.performance import timed, measure
from app.services.query_cache import QueryVectorCache
from dataclasses import dataclass
from typing import Protocol

from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext
from app.services.embedding import EmbeddingService


class SemanticSearchBackend(Protocol):
    def search(
        self,
        query_vector: list[float],
        *,
        context: VerifiedRetrievalContext,
        top_k: int,
        score_threshold: float | None = None,
    ) -> list[SemanticSearchResult]: ...


class DocumentRetrievalError(Exception):
    """Stable application error for embedding or vector-store failures."""


@dataclass(frozen=True)
class RetrievalOutcome:
    results: list[SemanticSearchResult]
    duration_ms: float


class AuthorizedDocumentRetriever:
    def __init__(
        self,
        embedding_service: EmbeddingService,
        backend: SemanticSearchBackend,
        score_threshold: float | None = None,
        cache: QueryVectorCache | None = None,
    ) -> None:
        self.cache = cache
        self.embedding_service = embedding_service
        self.backend = backend
        self.score_threshold = score_threshold

    @measure("semantic")
    def retrieve(
        self,
        question: str,
        *,
        context: VerifiedRetrievalContext,
        top_k: int,
    ) -> RetrievalOutcome:
        started_at = time.perf_counter()
        try:
            with timed("embedding"):
                query_vector = (self.cache.embed(self.embedding_service, question, context)
                                if self.cache else self.embedding_service.embed_query(question))
            with timed("vector_search"):
                results = self.backend.search(
                    query_vector,
                    context=context,
                    top_k=top_k,
                    score_threshold=self.score_threshold,
                )
        except (OSError, RuntimeError, ValueError) as error:
            raise DocumentRetrievalError("document retrieval failed") from error
        return RetrievalOutcome(
            results=results,
            duration_ms=(time.perf_counter() - started_at) * 1000,
        )
