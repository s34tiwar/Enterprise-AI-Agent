import numpy as np
import pytest

from app.core.config import Settings
from app.services.embedding import SentenceTransformerEmbeddingService


class FakeSentenceTransformer:
    def get_sentence_embedding_dimension(self) -> int:
        return 3

    def encode_document(self, texts: list[str], **kwargs: object) -> np.ndarray:
        return self._vectors(texts)

    def encode_query(self, texts: list[str], **kwargs: object) -> np.ndarray:
        return self._vectors(texts)

    def encode(self, texts: list[str], **kwargs: object) -> np.ndarray:
        return self._vectors(texts)

    @staticmethod
    def _vectors(texts: list[str]) -> np.ndarray:
        base = np.array([3.0, 4.0, 0.0], dtype=np.float32)
        return np.stack([base / np.linalg.norm(base) for _ in texts])


def test_embedding_service_batches_documents_and_single_query() -> None:
    service = SentenceTransformerEmbeddingService(
        Settings(
            _env_file=None,
            embedding_model_name="fake-model",
            embedding_model_revision="test-revision",
            embedding_batch_size=2,
        ),
        model=FakeSentenceTransformer(),
    )

    batch = service.embed_documents(["first", "second"])
    query = service.embed_query("question")

    assert service.dimension == 3
    assert len(batch.vectors) == 2
    assert np.linalg.norm(batch.vectors[0]) == pytest.approx(1)
    assert np.linalg.norm(query) == pytest.approx(1)
    assert batch.statistics.text_count == 2
    assert batch.statistics.embedding_model == "fake-model"
    assert batch.statistics.vector_dimension == 3
    assert batch.statistics.elapsed_ms >= 0
    assert batch.statistics.texts_per_second >= 0


def test_embedding_service_rejects_empty_text() -> None:
    service = SentenceTransformerEmbeddingService(
        Settings(_env_file=None, embedding_model_name="fake-model"),
        model=FakeSentenceTransformer(),
    )

    with pytest.raises(ValueError, match="empty"):
        service.embed_documents([""])
    with pytest.raises(ValueError, match="empty"):
        service.embed_query("  ")


class InvalidVectorModel(FakeSentenceTransformer):
    def encode_document(self, texts: list[str], **kwargs: object) -> np.ndarray:
        return np.zeros((len(texts), 3), dtype=np.float32)


def test_embedding_service_rejects_zero_vectors() -> None:
    service = SentenceTransformerEmbeddingService(
        Settings(_env_file=None, embedding_model_name="fake-model"),
        model=InvalidVectorModel(),
    )

    with pytest.raises(ValueError, match="zero vector"):
        service.embed_documents(["text"])
