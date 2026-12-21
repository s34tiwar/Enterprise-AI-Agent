"""Run a permission-aware CRM tool call with the local Ollama model."""

from app.core.config import get_settings
from app.models.crm import UserRole
from app.repositories.crm import CRMRepository
from app.services.crm_agent import CRMToolAgent
from app.services.ollama_client import create_ollama_client


def main() -> None:
    settings = get_settings()
    agent = CRMToolAgent(
        client=create_ollama_client(settings),
        repository=CRMRepository(),
        settings=settings,
    )
    result = agent.answer(
        question="Why was claim CLM-1001 delayed? Use CRM evidence.",
        tenant_id="TENANT-001",
        role=UserRole.CLAIMS_MANAGER,
    )

    print(f"Tool calls: {result.tool_names}")
    print(f"Authorized evidence: {result.evidence_ids}")
    print(result.metrics.model_dump_json(indent=2))
    print(f"Answer: {result.answer}")


if __name__ == "__main__":
    main()
