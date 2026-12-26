import numpy as np

from app.core.config import Settings
from app.models.agentic import RankedDocumentCandidate
from app.models.retrieval import SemanticSearchResult
from app.services.hybrid_search import reciprocal_rank_fusion
from app.services.reranker import CrossEncoderReranker


def result(chunk_id: str, score: float) -> SemanticSearchResult:
    return SemanticSearchResult(
        score=score,
        chunk_id=chunk_id,
        source_document_id=f"DOC-{chunk_id}",
        source_title=chunk_id,
        source_uri=f"kb://{chunk_id}",
        content=f"content {chunk_id}",
        tenant_id="TENANT-001",
        version="1.0",
        chunk_index=0,
    )


class FakeCrossEncoder:
    def __init__(self, scores: list[float]) -> None:
        self.scores = scores
        self.pairs: list[tuple[str, str]] = []

    def predict(self, pairs: list[tuple[str, str]], **kwargs: object) -> np.ndarray:
        self.pairs = pairs
        return np.asarray(self.scores[: len(pairs)])


def test_reranker_preserves_fusion_scores_and_uses_stable_ties() -> None:
    candidates = reciprocal_rank_fusion([[result("b", 0.9), result("a", 0.8)]])
    model = FakeCrossEncoder([0.5, 0.5])
    reranker = CrossEncoderReranker(
        Settings(_env_file=None, reranker_candidate_limit=10), model=model
    )

    outcome = reranker.rerank("query", candidates, top_k=2)

    assert [item.result.chunk_id for item in outcome.candidates] == ["b", "a"]
    assert all(item.reranker_score == 0.5 for item in outcome.candidates)
    assert all(item.rrf_score > 0 for item in outcome.candidates)
    assert outcome.scored_pairs == 2


def test_reranker_handles_empty_and_duplicate_passages() -> None:
    duplicate_a = result("a", 0.9)
    duplicate_b = result("b", 0.8).model_copy(update={"content": duplicate_a.content})
    candidates = [
        RankedDocumentCandidate(result=duplicate_a, rrf_score=0.2),
        RankedDocumentCandidate(result=duplicate_b, rrf_score=0.1),
    ]
    reranker = CrossEncoderReranker(Settings(_env_file=None), model=FakeCrossEncoder([1]))

    assert reranker.rerank("query", [], top_k=2).candidates == []
    assert reranker.rerank("query", candidates, top_k=2).scored_pairs == 1
