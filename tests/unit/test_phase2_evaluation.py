from decimal import Decimal
from pathlib import Path

from app.evaluation.phase2 import evaluate_agent, load_evaluation_cases
from app.models.crm import UserRole
from app.models.llm import LLMMetrics, ToolAgentResponse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "data" / "evaluation" / "phase2_questions.json"


class ExpectedResultAgent:
    def __init__(self, expected: dict[str, tuple[list[str], list[str]]]) -> None:
        self.expected = expected

    def answer(
        self,
        *,
        question: str,
        tenant_id: str,
        role: UserRole,
    ) -> ToolAgentResponse:
        tools, evidence = self.expected[question]
        return ToolAgentResponse(
            answer="Synthetic evaluation answer",
            tool_names=tools,
            evidence_ids=evidence,
            metrics=LLMMetrics(
                provider="ollama",
                model="test-model",
                model_calls=2,
                input_tokens=10,
                output_tokens=5,
                response_latency_ms=20,
                server_duration_ms=15,
                load_duration_ms=1,
                tool_duration_ms=2,
                estimated_api_cost_usd=Decimal("0"),
            ),
        )


def test_phase2_dataset_is_valid_and_covers_security_and_multi_tool_cases() -> None:
    cases = load_evaluation_cases(DATASET_PATH)

    assert len(cases) == 6
    assert any(not case.expected_evidence_ids for case in cases)
    assert any(len(case.expected_tools) > 1 for case in cases)
    assert {case.role for case in cases} >= {
        UserRole.CUSTOMER_SERVICE,
        UserRole.CLAIMS_MANAGER,
    }


def test_evaluation_scores_expected_tool_and_evidence_results() -> None:
    cases = load_evaluation_cases(DATASET_PATH)
    expected = {
        case.question: (case.expected_tools, case.expected_evidence_ids)
        for case in cases
    }

    report = evaluate_agent(ExpectedResultAgent(expected), cases)

    assert report.total_cases == 6
    assert report.passed_cases == 6
    assert report.pass_rate == 1
    assert report.tool_accuracy == 1
    assert report.evidence_accuracy == 1
