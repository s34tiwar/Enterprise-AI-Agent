"""Authorized keyword/semantic retrieval with reciprocal-rank fusion."""

import re
from app.core.performance import timed, measure
import time
from dataclasses import dataclass

from app.models.agentic import RankedDocumentCandidate
from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.keyword_search import KeywordSearchIndex
from app.services.rag_retrieval import AuthorizedDocumentRetriever


IDENTIFIER = re.compile(r"\b(?:CLM|CASE|CUST|DOC)-\d{4}\b", re.I)


def normalize_lexical_query(query: str) -> str:
    normalized = " ".join(query.split())
    identifiers = IDENTIFIER.findall(normalized)
    aliases = " ".join(identifier.replace("-", " ") for identifier in identifiers)
    return f"{normalized} {aliases}".strip()


def reciprocal_rank_fusion(
    ranked_lists: list[list[SemanticSearchResult]],
    *,
    rrf_k: int = 60,
) -> list[RankedDocumentCandidate]:
    if rrf_k <= 0:
        raise ValueError("rrf_k must be positive")
    candidates: dict[str, RankedDocumentCandidate] = {}
    for branch_index, ranked in enumerate(ranked_lists):
        for rank, result in enumerate(ranked, start=1):
            existing = candidates.get(result.chunk_id)
            increment = 1 / (rrf_k + rank)
            if existing is None:
                existing = RankedDocumentCandidate(result=result, rrf_score=0)
            update = {"rrf_score": existing.rrf_score + increment}
            if branch_index == 0:
                update.update(semantic_rank=rank, semantic_score=result.score)
            elif branch_index == 1:
                update.update(keyword_rank=rank, keyword_score=result.score)
            candidates[result.chunk_id] = existing.model_copy(update=update)
    return sorted(
        candidates.values(),
        key=lambda item: (-item.rrf_score, item.result.chunk_id),
    )


@dataclass(frozen=True)
class HybridSearchOutcome:
    candidates: list[RankedDocumentCandidate]
    semantic_results: list[SemanticSearchResult]
    keyword_results: list[SemanticSearchResult]
    duration_ms: float


class AuthorizedHybridSearch:
    def __init__(
        self,
        semantic: AuthorizedDocumentRetriever,
        chunks: DocumentChunkRepository,
        *,
        global_tenant_id: str = "GLOBAL",
        candidate_depth: int = 10,
        rrf_k: int = 60,
    ) -> None:
        self.semantic = semantic
        self.chunks = chunks
        self.global_tenant_id = global_tenant_id
        self.candidate_depth = candidate_depth
        self.rrf_k = rrf_k

    @measure("hybrid")
    def search(
        self,
        query: str,
        *,
        context: VerifiedRetrievalContext,
    ) -> HybridSearchOutcome:
        started_at = time.perf_counter()
        semantic = self.semantic.retrieve(
            query,
            context=context,
            top_k=self.candidate_depth,
        ).results
        with timed("keyword_index"):
            keyword_index = KeywordSearchIndex(global_tenant_id=self.global_tenant_id)
            for role in context.roles:
                for tenant_id in {context.tenant_id, self.global_tenant_id}:
                    for stored in self.chunks.list_documents(tenant_id, role):
                        keyword_index.upsert(stored.chunks)
        keyword = keyword_index.search(
            normalize_lexical_query(query),
            context=context,
            top_k=self.candidate_depth,
        )
        if not semantic and IDENTIFIER.search(query) is None:
            keyword = []
        candidates = reciprocal_rank_fusion(
            [semantic, keyword],
            rrf_k=self.rrf_k,
        )
        return HybridSearchOutcome(
            candidates=candidates,
            semantic_results=semantic,
            keyword_results=keyword,
            duration_ms=(time.perf_counter() - started_at) * 1000,
        )
