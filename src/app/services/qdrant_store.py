"""Persistent Qdrant Local vector store with payload-level authorization."""

import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models

from app.models.document import DocumentChunk
from app.models.retrieval import (
    ChunkEmbedding,
    SemanticSearchResult,
    VerifiedRetrievalContext,
)


class QdrantVectorStore:
    def __init__(
        self,
        path: Path | str,
        *,
        collection_name: str,
        dimension: int,
        global_tenant_id: str = "GLOBAL",
    ) -> None:
        if dimension <= 0:
            raise ValueError("dimension must be positive")
        self.dimension = dimension
        self.collection_name = collection_name
        self.global_tenant_id = global_tenant_id
        self.client = QdrantClient(path=str(path))
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.dimension,
                    distance=models.Distance.COSINE,
                ),
            )
            return
        collection = self.client.get_collection(self.collection_name)
        vector_config = collection.config.params.vectors
        if not isinstance(vector_config, models.VectorParams):
            raise ValueError("collection must use a single dense vector")
        if vector_config.size != self.dimension:
            raise ValueError("Qdrant collection dimension does not match embedding model")
        if vector_config.distance is not models.Distance.COSINE:
            raise ValueError("Qdrant collection must use cosine distance")

    @staticmethod
    def _point_id(chunk_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"chunk:{chunk_id}"))

    @staticmethod
    def _document_filter(tenant_id: str, document_id: str) -> models.Filter:
        return models.Filter(
            must=[
                models.FieldCondition(
                    key="tenant_id", match=models.MatchValue(value=tenant_id)
                ),
                models.FieldCondition(
                    key="source_document_id",
                    match=models.MatchValue(value=document_id),
                ),
            ]
        )

    def upsert(self, records: list[ChunkEmbedding]) -> None:
        if not records:
            return
        points = []
        for record in records:
            if record.vector_dimension != self.dimension:
                raise ValueError("embedding dimension does not match collection")
            chunk = record.chunk
            points.append(
                models.PointStruct(
                    id=self._point_id(chunk.chunk_id),
                    vector=record.vector,
                    payload={
                        "chunk_id": chunk.chunk_id,
                        "tenant_id": chunk.tenant_id,
                        "allowed_roles": [role.value for role in chunk.allowed_roles],
                        "source_document_id": chunk.source_document_id,
                        "record_fingerprint": record.record_fingerprint,
                        "embedding_model": record.embedding_model,
                        "embedding_revision": record.embedding_revision,
                        "chunk": chunk.model_dump(mode="json"),
                    },
                )
            )
        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True,
        )

    def document_fingerprints(
        self,
        tenant_id: str,
        document_id: str,
    ) -> dict[str, str]:
        records = self._scroll_all(self._document_filter(tenant_id, document_id))
        return {
            str(record.payload["chunk_id"]): str(record.payload["record_fingerprint"])
            for record in records
            if record.payload
        }

    def delete_ids(self, chunk_ids: set[str]) -> None:
        if not chunk_ids:
            return
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.PointIdsList(
                points=[self._point_id(chunk_id) for chunk_id in chunk_ids]
            ),
            wait=True,
        )

    def delete_document(self, tenant_id: str, document_id: str) -> int:
        existing = self.document_fingerprints(tenant_id, document_id)
        if existing:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(
                    filter=self._document_filter(tenant_id, document_id)
                ),
                wait=True,
            )
        return len(existing)

    def search(
        self,
        query_vector: list[float],
        *,
        context: VerifiedRetrievalContext,
        top_k: int,
        score_threshold: float | None = None,
    ) -> list[SemanticSearchResult]:
        if len(query_vector) != self.dimension:
            raise ValueError("query dimension does not match collection")
        authorization_filter = models.Filter(
            must=[
                models.Filter(
                    should=[
                        models.FieldCondition(
                            key="tenant_id",
                            match=models.MatchValue(value=context.tenant_id),
                        ),
                        models.FieldCondition(
                            key="tenant_id",
                            match=models.MatchValue(value=self.global_tenant_id),
                        ),
                    ]
                ),
                models.FieldCondition(
                    key="allowed_roles",
                    match=models.MatchAny(
                        any=[role.value for role in context.roles]
                    ),
                ),
            ]
        )
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=authorization_filter,
            limit=top_k,
            with_payload=True,
            score_threshold=score_threshold,
        )
        results = []
        for point in response.points:
            payload = point.payload or {}
            chunk = DocumentChunk.model_validate(payload["chunk"])
            results.append(
                SemanticSearchResult.from_chunk(chunk, float(point.score))
            )
        return results

    def count(self) -> int:
        return int(
            self.client.count(
                collection_name=self.collection_name,
                exact=True,
            ).count
        )

    def close(self) -> None:
        self.client.close()

    def _scroll_all(self, query_filter: models.Filter) -> list[models.Record]:
        records: list[models.Record] = []
        offset = None
        while True:
            page, offset = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=query_filter,
                limit=100,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            records.extend(page)
            if offset is None:
                return records
