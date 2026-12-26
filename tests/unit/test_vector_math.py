import numpy as np
import pytest

from app.services.vector_math import brute_force_top_k, cosine_similarity


def test_cosine_similarity_known_vectors_and_normalization() -> None:
    assert cosine_similarity([1, 0], [1, 0]) == pytest.approx(1)
    assert cosine_similarity([1, 0], [-1, 0]) == pytest.approx(-1)
    assert cosine_similarity([2, 0], [10, 0]) == pytest.approx(1)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0)


def test_cosine_similarity_handles_zero_and_mismatched_vectors() -> None:
    assert cosine_similarity([0, 0], [1, 0]) == 0
    with pytest.raises(ValueError, match="matching"):
        cosine_similarity([1, 2], [1, 2, 3])
    with pytest.raises(ValueError, match="one-dimensional"):
        cosine_similarity([[1, 2]], [[1, 2]])


def test_brute_force_top_k_orders_scores_and_ties_deterministically() -> None:
    results = brute_force_top_k(
        [1, 0],
        np.array([[0, 1], [1, 0], [1, 0]], dtype=np.float32),
        top_k=3,
        identifiers=["zero", "b", "a"],
    )

    assert [index for index, _ in results] == [2, 1, 0]
    assert [score for _, score in results] == pytest.approx([1, 1, 0])


def test_brute_force_top_k_validates_shapes_and_empty_input() -> None:
    assert brute_force_top_k([1, 0], np.empty((0, 2)), top_k=3) == []
    with pytest.raises(ValueError, match="positive"):
        brute_force_top_k([1], [[1]], top_k=0)
    with pytest.raises(ValueError, match="matching"):
        brute_force_top_k([1, 0], [[1, 0, 0]], top_k=1)
