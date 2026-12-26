"""Reusable local Sentence Transformers embedding service."""

import time
from importlib import metadata as package_metadata
from typing import Any, Protocol

import numpy as np

from app.core.config import Settings, get_settings
from app.models.retrieval import EmbeddingBatch, EmbeddingBatchStatistics


class EmbeddingService(Protocol):
    model_name: str
    model_revision: str
    dimension: int

    def embed_documents(self, texts: list[str]) -> EmbeddingBatch: ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbeddingService:
    def __init__(
        self,
        settings: Settings | None = None,
        model: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.embedding_model_name
        self.model_revision = self.settings.embedding_model_revision
        if model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(
                self.model_name,
                revision=self.model_revision,
                device=self.settings.embedding_device,
            )
        self.model = model
        dimension_getter = getattr(self.model, "get_embedding_dimension", None)
        if dimension_getter is None:
            dimension_getter = self.model.get_sentence_embedding_dimension
        dimension = dimension_getter()
        if not dimension:
            raise ValueError("embedding model did not report a vector dimension")
        self.dimension = int(dimension)
        self.library_version = package_metadata.version("sentence-transformers")

    def embed_documents(self, texts: list[str]) -> EmbeddingBatch:
        if any(not text.strip() for text in texts):
            raise ValueError("document text cannot be empty")
        started_at = time.perf_counter()
        if not texts:
            vectors: list[list[float]] = []
        else:
            encode = getattr(self.model, "encode_document", self.model.encode)
            raw_vectors = encode(
                texts,
                batch_size=self.settings.embedding_batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            )
            vectors = self._validate_vectors(raw_vectors, len(texts))
        elapsed_ms = (time.perf_counter() - started_at) * 1000
        return EmbeddingBatch(
            vectors=vectors,
            statistics=EmbeddingBatchStatistics(
                embedding_model=self.model_name,
                embedding_revision=self.model_revision,
                vector_dimension=self.dimension,
                text_count=len(texts),
                elapsed_ms=elapsed_ms,
                texts_per_second=(
                    len(texts) / (elapsed_ms / 1000) if elapsed_ms > 0 else 0
                ),
            ),
        )

    def embed_query(self, text: str) -> list[float]:
        if not text.strip():
            raise ValueError("query text cannot be empty")
        encode = getattr(self.model, "encode_query", self.model.encode)
        raw_vector = encode(
            [text],
            batch_size=1,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return self._validate_vectors(raw_vector, 1)[0]

    def _validate_vectors(self, values: Any, expected_count: int) -> list[list[float]]:
        matrix = np.asarray(values, dtype=np.float32)
        if matrix.shape != (expected_count, self.dimension):
            raise ValueError(
                "embedding output shape does not match text count and model dimension"
            )
        if not np.all(np.isfinite(matrix)):
            raise ValueError("embedding output contains non-finite values")
        norms = np.linalg.norm(matrix, axis=1)
        if np.any(norms == 0):
            raise ValueError("embedding model returned a zero vector")
        if not np.allclose(norms, 1.0, atol=1e-4):
            raise ValueError("embedding vectors must be L2-normalized")
        return matrix.tolist()
