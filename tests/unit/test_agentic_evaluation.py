from pathlib import Path

from app.evaluation.agentic import (
    decomposition_coverage,
    load_agentic_cases,
    ranked_metrics,
    routing_correct,
)
from app.services.query_planner import RuleBasedQueryPlanner


def test_phase6_dataset_and_planning_metrics() -> None:
    cases = load_agentic_cases(Path("data/evaluation/phase6_agentic.json"))
    planner = RuleBasedQueryPlanner()

    assert len(cases) == 14
    scores = [
        (
            routing_correct(case, (plan := planner.plan(case.question).plan)),
            decomposition_coverage(case, plan),
        )
        for case in cases
    ]
    assert sum(correct for correct, _ in scores) / len(scores) >= 0.9
    assert sum(coverage for _, coverage in scores) / len(scores) >= 0.9


def test_ranked_metrics_calculate_recall_mrr_and_ndcg() -> None:
    metrics = ranked_metrics(["wrong", "relevant"], ["relevant"], k=2)
    assert metrics["recall_at_k"] == 1
    assert metrics["mrr"] == 0.5
    assert 0 < metrics["ndcg_at_k"] < 1
