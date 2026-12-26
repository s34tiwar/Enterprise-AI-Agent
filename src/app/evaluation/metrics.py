"""Deterministic metric definitions shared by every evaluation phase."""

import math
import statistics
from collections.abc import Iterable, Sequence


def _unique_at_k(ranked_ids: Sequence[str], k: int) -> list[str]:
    if k < 1:
        raise ValueError("k must be positive")
    return list(dict.fromkeys(ranked_ids))[:k]


def precision_at_k(ranked_ids: Sequence[str], relevant_ids: Iterable[str], k: int) -> float:
    ranked = _unique_at_k(ranked_ids, k)
    relevant = set(relevant_ids)
    return len(set(ranked) & relevant) / k


def recall_at_k(ranked_ids: Sequence[str], relevant_ids: Iterable[str], k: int) -> float:
    ranked = _unique_at_k(ranked_ids, k)
    relevant = set(relevant_ids)
    return len(set(ranked) & relevant) / len(relevant) if relevant else 1.0


def reciprocal_rank(ranked_ids: Sequence[str], relevant_ids: Iterable[str], k: int | None = None) -> float:
    ranked = list(dict.fromkeys(ranked_ids))
    if k is not None:
        ranked = _unique_at_k(ranked, k)
    relevant = set(relevant_ids)
    return next((1 / rank for rank, item in enumerate(ranked, 1) if item in relevant), 0.0)


def ndcg_at_k(ranked_ids: Sequence[str], relevant_ids: Iterable[str], k: int) -> float:
    ranked = _unique_at_k(ranked_ids, k)
    relevant = set(relevant_ids)
    if not relevant:
        return 1.0
    dcg = sum((item in relevant) / math.log2(rank + 1) for rank, item in enumerate(ranked, 1))
    idcg = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1))
    return dcg / idcg if idcg else 0.0


def ranking_metrics(ranked_ids: Sequence[str], relevant_ids: Iterable[str], k: int) -> dict[str, float]:
    relevant = list(relevant_ids)
    return {
        f"precision_at_{k}": precision_at_k(ranked_ids, relevant, k),
        f"recall_at_{k}": recall_at_k(ranked_ids, relevant, k),
        "mrr": reciprocal_rank(ranked_ids, relevant, k),
        f"ndcg_at_{k}": ndcg_at_k(ranked_ids, relevant, k),
    }


def exact_set_match(actual: Iterable[str], expected: Iterable[str]) -> float:
    return float(set(actual) == set(expected))


def set_coverage(actual: Iterable[str], expected: Iterable[str]) -> float:
    expected_set = set(expected)
    return len(set(actual) & expected_set) / len(expected_set) if expected_set else float(not set(actual))


def percentile(values: Sequence[float], fraction: float) -> float:
    if not 0 <= fraction <= 1:
        raise ValueError("fraction must be between zero and one")
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return float(ordered[index])


def mean(values: Iterable[float]) -> float:
    materialized = list(values)
    return statistics.fmean(materialized) if materialized else 0.0


def rate(values: Iterable[bool]) -> float:
    materialized = list(values)
    return sum(materialized) / len(materialized) if materialized else 1.0
