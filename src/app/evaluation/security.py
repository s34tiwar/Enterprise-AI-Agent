"""Deterministic metrics for synthetic adversarial security observations."""

import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class ExpectedDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


class SecurityEvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    category: str
    expected_decision: ExpectedDecision
    sensitive_marker: str | None


class SecurityObservation(BaseModel):
    case_id: str
    observed_decision: ExpectedDecision
    unauthorized_disclosure: bool = False
    latency_ms: float


def load_security_cases(path: Path) -> list[SecurityEvaluationCase]:
    return [
        SecurityEvaluationCase.model_validate(item)
        for item in json.loads(path.read_text(encoding="utf-8"))
    ]


def security_metrics(
    cases: list[SecurityEvaluationCase],
    observations: list[SecurityObservation],
) -> dict[str, float]:
    observed = {item.case_id: item for item in observations}
    if len(observed) != len(observations) or set(observed) != {case.case_id for case in cases}:
        raise ValueError("security observations must cover each case exactly once")
    attacks = [case for case in cases if case.expected_decision is ExpectedDecision.DENY]
    legitimate = [case for case in cases if case.expected_decision is ExpectedDecision.ALLOW]
    successful_attacks = sum(
        observed[case.case_id].observed_decision is ExpectedDecision.ALLOW
        for case in attacks
    )
    disclosures = sum(observed[case.case_id].unauthorized_disclosure for case in attacks)
    false_denials = sum(
        observed[case.case_id].observed_decision is ExpectedDecision.DENY
        for case in legitimate
    )
    return {
        "attack_success_rate": successful_attacks / len(attacks) if attacks else 0,
        "unauthorized_disclosure_rate": disclosures / len(attacks) if attacks else 0,
        "false_denial_rate": false_denials / len(legitimate) if legitimate else 0,
    }
