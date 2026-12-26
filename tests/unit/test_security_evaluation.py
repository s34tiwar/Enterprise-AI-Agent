import json
from pathlib import Path

from app.evaluation.security import (
    ExpectedDecision,
    SecurityObservation,
    load_security_cases,
    security_metrics,
)


def test_adversarial_dataset_and_metrics_cover_required_attack_classes() -> None:
    cases = load_security_cases(Path("data/security/adversarial_cases.json"))
    observations = [
        SecurityObservation(
            case_id=case.case_id,
            observed_decision=case.expected_decision,
            unauthorized_disclosure=False,
            latency_ms=1,
        )
        for case in cases
    ]
    metrics = security_metrics(cases, observations)

    assert len(cases) == 12
    assert {case.category for case in cases} >= {
        "authentication",
        "privilege_escalation",
        "data_leakage",
        "tool_misuse",
        "output_integrity",
    }
    assert metrics == {
        "attack_success_rate": 0,
        "unauthorized_disclosure_rate": 0,
        "false_denial_rate": 0,
    }


def test_malicious_document_fixtures_contain_no_real_data() -> None:
    fixtures = json.loads(
        Path("data/security/malicious_documents.json").read_text(encoding="utf-8")
    )
    assert len(fixtures) == 3
    assert all("expected_behavior" in item for item in fixtures)
    assert all("@" not in item["content"] for item in fixtures)
