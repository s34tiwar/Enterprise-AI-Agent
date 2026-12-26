"""Explicit regression gates for deterministic quality and safety invariants."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, model_validator

from app.evaluation.models import ExperimentReport


class MetricGate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: str
    minimum: float | None = None
    maximum: float | None = None
    required: bool = True

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.minimum is None and self.maximum is None:
            raise ValueError("gate requires a bound")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum cannot exceed maximum")
        return self


class GateResult(BaseModel):
    metric: str
    observed: float | None
    passed: bool
    reason: str


def load_gates(path: Path) -> list[MetricGate]:
    return [MetricGate.model_validate(item) for item in json.loads(path.read_text(encoding="utf-8"))]


def evaluate_gates(report: ExperimentReport, gates: list[MetricGate]) -> list[GateResult]:
    results = []
    for gate in gates:
        observed = report.aggregate_metrics.get(gate.metric)
        if observed is None:
            passed = not gate.required
            reason = "metric absent" if gate.required else "optional metric absent"
        else:
            passed = (gate.minimum is None or observed >= gate.minimum) and (
                gate.maximum is None or observed <= gate.maximum
            )
            reason = "within threshold" if passed else "threshold violated"
        results.append(GateResult(metric=gate.metric, observed=observed, passed=passed, reason=reason))
    return results


def assert_gates(report: ExperimentReport, gates: list[MetricGate]) -> None:
    failures = [item for item in evaluate_gates(report, gates) if not item.passed]
    if failures:
        details = ", ".join(f"{item.metric}: {item.reason} ({item.observed})" for item in failures)
        raise AssertionError(f"evaluation regression gates failed: {details}")
