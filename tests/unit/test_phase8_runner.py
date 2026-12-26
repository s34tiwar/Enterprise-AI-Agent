import asyncio
from pathlib import Path

import pytest

from app.evaluation.dataset import load_eval_cases
from app.evaluation.models import (
    CaseEvalResult,
    DatasetSplit,
    ExperimentConfig,
    ExperimentVariant,
    FailureCategory,
)
from app.evaluation.runner import run_experiment


@pytest.mark.asyncio
async def test_runner_collects_metrics_and_classifies_timeouts() -> None:
    cases = load_eval_cases(Path("data/evaluation/phase8/cases.json"))
    selected_id = next(case.case_id for case in cases if case.split is DatasetSplit.TEST)

    async def evaluator(case, repetition):
        if case.case_id == selected_id:
            raise asyncio.TimeoutError()
        return CaseEvalResult(
            case_id=case.case_id,
            repetition=repetition,
            total_latency_ms=2,
            metrics={"routing_accuracy": 1},
        )

    config = ExperimentConfig(
        experiment_id="runner-test",
        dataset_version="phase8-v1",
        variant=ExperimentVariant.HYBRID,
        split=DatasetSplit.TEST,
        concurrency=4,
    )
    report = await run_experiment(config, cases, evaluator)

    assert len(report.results) == 24
    assert report.failures_by_category == {FailureCategory.TIMEOUT.value: 1}
    assert report.aggregate_metrics["routing_accuracy"] == 1
    assert report.aggregate_metrics["sample_count"] == 24
