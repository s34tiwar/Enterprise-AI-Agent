"""Labeled tool-routing and evidence evaluation for Phase 2."""

import json
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field, computed_field

from app.models.crm import UserRole
from app.models.llm import ToolAgentResponse


class AgentUnderEvaluation(Protocol):
    def answer(
        self,
        *,
        question: str,
        tenant_id: str,
        role: UserRole,
    ) -> ToolAgentResponse: ...


class EvaluationCase(BaseModel):
    case_id: str = Field(min_length=1)
    question: str = Field(min_length=3)
    tenant_id: str = Field(min_length=1)
    role: UserRole
    expected_tools: list[str]
    expected_evidence_ids: list[str]


class EvaluationCaseResult(BaseModel):
    case_id: str
    tool_selection_correct: bool
    evidence_correct: bool
    actual_tools: list[str]
    actual_evidence_ids: list[str]
    latency_ms: float
    error: str | None = None

    @computed_field
    @property
    def passed(self) -> bool:
        return self.tool_selection_correct and self.evidence_correct and self.error is None


class EvaluationReport(BaseModel):
    results: list[EvaluationCaseResult]

    @computed_field
    @property
    def total_cases(self) -> int:
        return len(self.results)

    @computed_field
    @property
    def passed_cases(self) -> int:
        return sum(result.passed for result in self.results)

    @computed_field
    @property
    def pass_rate(self) -> float:
        return self.passed_cases / self.total_cases if self.total_cases else 0

    @computed_field
    @property
    def tool_accuracy(self) -> float:
        if not self.total_cases:
            return 0
        return sum(result.tool_selection_correct for result in self.results) / self.total_cases

    @computed_field
    @property
    def evidence_accuracy(self) -> float:
        if not self.total_cases:
            return 0
        return sum(result.evidence_correct for result in self.results) / self.total_cases


def load_evaluation_cases(path: Path) -> list[EvaluationCase]:
    raw_cases = json.loads(path.read_text(encoding="utf-8"))
    return [EvaluationCase.model_validate(raw_case) for raw_case in raw_cases]


def evaluate_agent(
    agent: AgentUnderEvaluation,
    cases: list[EvaluationCase],
) -> EvaluationReport:
    results: list[EvaluationCaseResult] = []
    for case in cases:
        try:
            response = agent.answer(
                question=case.question,
                tenant_id=case.tenant_id,
                role=case.role,
            )
            actual_tools = list(dict.fromkeys(response.tool_names))
            actual_evidence = list(dict.fromkeys(response.evidence_ids))
            results.append(
                EvaluationCaseResult(
                    case_id=case.case_id,
                    tool_selection_correct=set(actual_tools) == set(case.expected_tools),
                    evidence_correct=set(actual_evidence)
                    == set(case.expected_evidence_ids),
                    actual_tools=actual_tools,
                    actual_evidence_ids=actual_evidence,
                    latency_ms=response.metrics.response_latency_ms,
                )
            )
        except Exception as error:  # Report failures without aborting the evaluation run.
            results.append(
                EvaluationCaseResult(
                    case_id=case.case_id,
                    tool_selection_correct=False,
                    evidence_correct=False,
                    actual_tools=[],
                    actual_evidence_ids=[],
                    latency_ms=0,
                    error=type(error).__name__,
                )
            )
    return EvaluationReport(results=results)
