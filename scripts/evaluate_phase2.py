"""Run the Phase 2 labeled evaluation against local Ollama."""

from pathlib import Path

from app.core.config import get_settings
from app.evaluation.phase2 import evaluate_agent, load_evaluation_cases
from app.repositories.crm import CRMRepository
from app.services.crm_agent import CRMToolAgent
from app.services.ollama_client import create_ollama_client

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    settings = get_settings()
    agent = CRMToolAgent(
        client=create_ollama_client(settings),
        repository=CRMRepository(),
        settings=settings,
    )
    cases = load_evaluation_cases(
        PROJECT_ROOT / "data" / "evaluation" / "phase2_questions.json"
    )
    report = evaluate_agent(agent, cases)
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
