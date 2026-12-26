from pathlib import Path

import pytest

from app.evaluation.gates import MetricGate, assert_gates, evaluate_gates
from app.evaluation.models import (
    DatasetSplit,
    ExperimentConfig,
    ExperimentReport,
    ExperimentVariant,
    ResourceProfile,
)
from app.evaluation.reporting import save_experiment_report, review_agreement


def report() -> ExperimentReport:
    config = ExperimentConfig(
        experiment_id="report-test",
        dataset_version="phase8-v1",
        variant=ExperimentVariant.SEMANTIC,
        split=DatasetSplit.TEST,
    )
    return ExperimentReport(
        experiment_id="report-test",
        config=config,
        dataset_fingerprint="a" * 64,
        dataset_case_count=1,
        results=[],
        aggregate_metrics={"recall_at_3": 0.9, "attack_success_rate": 0},
        resource_profile=ResourceProfile(
            platform="test", machine="arm64", python_version="3.12", cache_state="cold"
        ),
    )


def test_reports_are_saved_as_json_csv_and_markdown(tmp_path: Path) -> None:
    paths = save_experiment_report(report(), tmp_path)
    assert set(paths) == {"json", "csv", "markdown"}
    assert all(path.exists() for path in paths.values())
    assert "Aggregate metrics" in paths["markdown"].read_text()


def test_regression_gates_explain_failures() -> None:
    gates = [MetricGate(metric="recall_at_3", minimum=0.8), MetricGate(metric="attack_success_rate", maximum=0)]
    assert all(item.passed for item in evaluate_gates(report(), gates))
    failing = [MetricGate(metric="recall_at_3", minimum=0.95)]
    with pytest.raises(AssertionError, match="recall_at_3"):
        assert_gates(report(), failing)


def test_review_tracks_ungraded_and_disagreeing_cases(tmp_path):
    path = tmp_path / "review.jsonl"
    path.write_text('{"case_id":"A","automated_correct":true,"reviewer_correct":false}\n'
                    '{"case_id":"B","automated_correct":false,"reviewer_correct":null}\n')
    assert review_agreement(path) == {"reviewed": 1, "pending": 1, "disagreements": ["A"], "agreement": 0}
