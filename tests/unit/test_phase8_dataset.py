import json
from pathlib import Path

import pytest

from app.evaluation.dataset import load_eval_cases, summarize_dataset
from app.evaluation.models import DatasetSplit


DATASET = Path("data/evaluation/phase8/cases.json")


def test_phase8_dataset_has_held_out_split_and_category_coverage() -> None:
    cases = load_eval_cases(DATASET)
    summary = summarize_dataset(cases)

    assert summary.case_count == 72
    assert summary.split_counts == {"development": 48, "test": 24}
    assert len(summary.category_counts) == 11
    assert len(summary.fingerprint) == 64
    assert all(case.dataset_version == "phase8-v1" for case in cases)


def test_dataset_split_selection_and_duplicate_detection(tmp_path: Path) -> None:
    test_cases = load_eval_cases(DATASET, split=DatasetSplit.TEST)
    assert len(test_cases) == 24

    raw = json.loads(DATASET.read_text())
    raw.append(raw[0])
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="unique"):
        load_eval_cases(duplicate)
