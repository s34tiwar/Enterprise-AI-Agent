"""Pinned local cross-encoder reranking for authorized candidates."""

import math
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.core.performance import measure
from app.core.config import Settings, get_settings
from app.models.agentic import RankedDocumentCandidate


@dataclass(frozen=True)
class RerankingOutcome:
    candidates: list[RankedDocumentCandidate]
    duration_ms: float
    scored_pairs: int


class CrossEncoderReranker:
    def __init__(
        self,
        settings: Settings | None = None,
        model: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.reranker_model_name
        self.model_revision = self.settings.reranker_model_revision
        if model is None:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder(
                self.model_name,
                revision=self.model_revision,
                device=self.settings.embedding_device,
            )
        self.model = model

    @measure("reranking")
    def rerank(
        self,
        query: str,
        candidates: list[RankedDocumentCandidate],
        *,
        top_k: int,
    ) -> RerankingOutcome:
        started_at = time.perf_counter()
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        unique: list[RankedDocumentCandidate] = []
        seen_chunks: set[str] = set()
        seen_content: set[str] = set()
        for candidate in candidates[: self.settings.reranker_candidate_limit]:
            content_key = " ".join(candidate.result.content.casefold().split())
            if candidate.result.chunk_id in seen_chunks or content_key in seen_content:
                continue
            seen_chunks.add(candidate.result.chunk_id)
            seen_content.add(content_key)
            unique.append(candidate)
        if not unique:
            return RerankingOutcome([], (time.perf_counter() - started_at) * 1000, 0)
        raw_scores = self.model.predict(
            [(query, item.result.content) for item in unique],
            batch_size=self.settings.reranker_batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        scores = np.asarray(raw_scores, dtype=float).reshape(-1)
        if len(scores) != len(unique) or not all(math.isfinite(score) for score in scores):
            raise ValueError("reranker returned invalid scores")
        reranked = [
            candidate.model_copy(update={"reranker_score": float(score)})
            for candidate, score in zip(unique, scores, strict=True)
        ]
        reranked.sort(
            key=lambda item: (
                -float(item.reranker_score or 0),
                -item.rrf_score,
                item.result.chunk_id,
            )
        )
        return RerankingOutcome(
            candidates=reranked[:top_k],
            duration_ms=(time.perf_counter() - started_at) * 1000,
            scored_pairs=len(unique),
        )
