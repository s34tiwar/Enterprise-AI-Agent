"""Transparent NumPy implementations of cosine similarity and exact top-k."""

import numpy as np
from numpy.typing import ArrayLike, NDArray


def cosine_similarity(left: ArrayLike, right: ArrayLike) -> float:
    left_vector = np.asarray(left, dtype=np.float32)
    right_vector = np.asarray(right, dtype=np.float32)
    if left_vector.ndim != 1 or right_vector.ndim != 1:
        raise ValueError("cosine similarity requires one-dimensional vectors")
    if left_vector.shape != right_vector.shape:
        raise ValueError("vectors must have matching dimensions")
    left_norm = float(np.linalg.norm(left_vector))
    right_norm = float(np.linalg.norm(right_vector))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    score = float(np.dot(left_vector, right_vector) / (left_norm * right_norm))
    return max(-1.0, min(1.0, score))


def brute_force_top_k(
    query: ArrayLike,
    vectors: ArrayLike,
    *,
    top_k: int,
    identifiers: list[str] | None = None,
) -> list[tuple[int, float]]:
    if top_k <= 0:
        raise ValueError("top_k must be positive")
    query_vector = np.asarray(query, dtype=np.float32)
    matrix: NDArray[np.float32] = np.asarray(vectors, dtype=np.float32)
    if query_vector.ndim != 1:
        raise ValueError("query must be one-dimensional")
    if matrix.ndim != 2:
        raise ValueError("vectors must be a two-dimensional matrix")
    if matrix.shape[1] != query_vector.shape[0]:
        raise ValueError("query and indexed vectors must have matching dimensions")
    if identifiers is not None and len(identifiers) != matrix.shape[0]:
        raise ValueError("identifier count must match vector count")
    if matrix.shape[0] == 0:
        return []

    query_norm = float(np.linalg.norm(query_vector))
    row_norms = np.linalg.norm(matrix, axis=1)
    denominator = row_norms * query_norm
    scores = np.divide(
        matrix @ query_vector,
        denominator,
        out=np.zeros(matrix.shape[0], dtype=np.float32),
        where=denominator != 0,
    )
    keys = identifiers or [str(index) for index in range(matrix.shape[0])]
    ordered = sorted(
        range(matrix.shape[0]),
        key=lambda index: (-float(scores[index]), keys[index]),
    )
    return [(index, float(scores[index])) for index in ordered[:top_k]]
