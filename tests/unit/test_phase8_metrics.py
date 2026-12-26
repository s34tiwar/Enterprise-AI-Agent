import math

import pytest

from app.evaluation.metrics import (
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_hand_calculated_ranking_metrics_and_deduplication() -> None:
    ranked = ["A", "A", "B", "C"]
    relevant = ["B", "C"]

    assert precision_at_k(ranked, relevant, 3) == pytest.approx(2 / 3)
    assert recall_at_k(ranked, relevant, 3) == 1
    assert reciprocal_rank(ranked, relevant, 3) == 0.5
    expected = ((1 / math.log2(3)) + (1 / math.log2(4))) / (1 + 1 / math.log2(3))
    assert ndcg_at_k(ranked, relevant, 3) == pytest.approx(expected)


def test_empty_relevance_and_nearest_rank_percentiles() -> None:
    assert recall_at_k([], [], 3) == 1
    assert ndcg_at_k([], [], 3) == 1
    assert precision_at_k([], [], 3) == 0
    assert percentile([10, 20, 30, 40], 0.95) == 40
    with pytest.raises(ValueError):
        precision_at_k([], [], 0)
