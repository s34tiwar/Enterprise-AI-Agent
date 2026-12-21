"""Compare how retrieved context changes a local model's answer and token usage."""

import json
from pathlib import Path
from typing import Any

from app.services.llm import OllamaLLMService


PROJECT_ROOT = Path(__file__).resolve().parents[1]
QUESTION = "Why was customer CUST-1001's claim delayed, and what should happen next?"
SYSTEM_PROMPT = (
    "You are an enterprise claims assistant. Use only the supplied evidence. "
    "If evidence is missing, say you do not have enough evidence. Be concise."
)


def load_json(relative_path: str) -> list[dict[str, Any]]:
    path = PROJECT_ROOT / relative_path
    return json.loads(path.read_text(encoding="utf-8"))


def find_record(records: list[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    return next(record for record in records if record[key] == value)


def build_prompts() -> list[tuple[str, str]]:
    claim = find_record(load_json("data/crm/claims.json"), "claim_id", "CLM-1001")
    case = find_record(load_json("data/crm/cases.json"), "case_id", "CASE-1001")
    procedure = find_record(
        load_json("data/documents/documents.json"),
        "document_id",
        "DOC-1001",
    )

    crm_evidence = json.dumps({"claim": claim, "case": case}, indent=2)
    policy_evidence = json.dumps({"procedure": procedure}, indent=2)

    return [
        ("question only", QUESTION),
        ("question + CRM", f"Question: {QUESTION}\n\nCRM evidence:\n{crm_evidence}"),
        (
            "question + CRM + procedure",
            f"Question: {QUESTION}\n\nCRM evidence:\n{crm_evidence}"
            f"\n\nProcedure evidence:\n{policy_evidence}",
        ),
    ]


def main() -> None:
    service = OllamaLLMService()

    for label, prompt in build_prompts():
        result = service.generate(system_prompt=SYSTEM_PROMPT, user_prompt=prompt)
        print(f"\n--- {label} ---")
        print(f"model: {result.metrics.model}")
        print(f"input tokens: {result.metrics.input_tokens}")
        print(f"output tokens: {result.metrics.output_tokens}")
        print(f"total tokens: {result.metrics.total_tokens}")
        print(f"latency: {result.metrics.response_latency_ms:.1f} ms")
        print(f"API cost: ${result.metrics.estimated_api_cost_usd}")
        print(f"answer: {result.text.strip()}")


if __name__ == "__main__":
    main()
