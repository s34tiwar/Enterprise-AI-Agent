"""Simple lexical baseline for comparison with semantic retrieval."""

import math
import re
from collections import Counter

from app.core.performance import measure
from app.models.document import DocumentChunk
from app.models.retrieval import SemanticSearchResult, VerifiedRetrievalContext

TOKEN = re.compile(r"[\w'-]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN.findall(text)]


class KeywordSearchIndex:
    def __init__(self, *, global_tenant_id: str = "GLOBAL") -> None:
        self.global_tenant_id = global_tenant_id
        self._chunks: dict[str, DocumentChunk] = {}

    def upsert(self, chunks: list[DocumentChunk]) -> None:
        for chunk in chunks:
            self._chunks[chunk.chunk_id] = chunk

    def delete_document(self, tenant_id: str, document_id: str) -> int:
        ids = [
            chunk_id
            for chunk_id, chunk in self._chunks.items()
            if chunk.tenant_id == tenant_id
            and chunk.source_document_id == document_id
        ]
        for chunk_id in ids:
            del self._chunks[chunk_id]
        return len(ids)

    @measure("keyword")
    def search(
        self,
        query: str,
        *,
        context: VerifiedRetrievalContext,
        top_k: int,
    ) -> list[SemanticSearchResult]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        query_counts = Counter(tokenize(query))
        if not query_counts:
            return []
        scored: list[tuple[DocumentChunk, float]] = []
        for chunk in self._chunks.values():
            if chunk.tenant_id not in {context.tenant_id, self.global_tenant_id}:
                continue
            if not set(chunk.allowed_roles).intersection(context.roles):
                continue
            document_counts = Counter(tokenize(chunk.content))
            numerator = sum(
                query_counts[token] * document_counts[token] for token in query_counts
            )
            if numerator == 0:
                continue
            query_norm = math.sqrt(sum(value * value for value in query_counts.values()))
            document_norm = math.sqrt(
                sum(value * value for value in document_counts.values())
            )
            score = numerator / (query_norm * document_norm)
            scored.append((chunk, score))
        scored.sort(key=lambda item: (-item[1], item[0].chunk_id))
        return [
            SemanticSearchResult.from_chunk(chunk, score)
            for chunk, score in scored[:top_k]
        ]
