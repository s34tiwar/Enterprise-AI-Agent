"""Exact NumPy cosine-search baseline with pre-scoring authorization."""

from app.models.retrieval import (
    ChunkEmbedding,
    SemanticSearchResult,
    VerifiedRetrievalContext,
)
from app.services.vector_math import brute_force_top_k


class NumpyVectorIndex:
    def __init__(self, dimension: int, *, global_tenant_id: str = "GLOBAL") -> None:
        if dimension <= 0:
            raise ValueError("dimension must be positive")
        self.dimension = dimension
        self.global_tenant_id = global_tenant_id
        self._records: dict[str, ChunkEmbedding] = {}

    def upsert(self, records: list[ChunkEmbedding]) -> None:
        for record in records:
            if record.vector_dimension != self.dimension:
                raise ValueError("embedding dimension does not match index dimension")
            self._records[record.chunk.chunk_id] = record

    def document_fingerprints(
        self,
        tenant_id: str,
        document_id: str,
    ) -> dict[str, str]:
        return {
            chunk_id: record.record_fingerprint
            for chunk_id, record in self._records.items()
            if record.chunk.tenant_id == tenant_id
            and record.chunk.source_document_id == document_id
        }

    def delete_ids(self, chunk_ids: set[str]) -> None:
        for chunk_id in chunk_ids:
            self._records.pop(chunk_id, None)

    def delete_document(self, tenant_id: str, document_id: str) -> int:
        chunk_ids = set(self.document_fingerprints(tenant_id, document_id))
        self.delete_ids(chunk_ids)
        return len(chunk_ids)

    def search(
        self,
        query_vector: list[float],
        *,
        context: VerifiedRetrievalContext,
        top_k: int,
        score_threshold: float | None = None,
    ) -> list[SemanticSearchResult]:
        eligible = [
            record
            for record in self._records.values()
            if record.chunk.tenant_id
            in {context.tenant_id, self.global_tenant_id}
            and set(record.chunk.allowed_roles).intersection(context.roles)
        ]
        eligible.sort(key=lambda record: record.chunk.chunk_id)
        if not eligible:
            return []
        ranked = brute_force_top_k(
            query_vector,
            [record.vector for record in eligible],
            top_k=top_k,
            identifiers=[record.chunk.chunk_id for record in eligible],
        )
        results = [
            SemanticSearchResult.from_embedding(eligible[index], score)
            for index, score in ranked
            if score_threshold is None or score >= score_threshold
        ]
        return results
