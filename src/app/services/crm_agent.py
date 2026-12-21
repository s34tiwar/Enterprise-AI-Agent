"""Permission-aware CRM tools and bounded local-model orchestration."""

import json
import time
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings, get_settings
from app.models.crm import UserRole
from app.models.llm import ToolAgentResponse
from app.repositories.crm import CRMRepository
from app.services.llm_metrics import build_ollama_metrics
from app.services.ollama_client import LLMMaxStepsError, OllamaChatClient


def _tool_definition(name: str, description: str, argument_name: str) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "required": [argument_name],
                "properties": {
                    argument_name: {
                        "type": "string",
                        "description": f"CRM identifier named {argument_name}.",
                    }
                },
                "additionalProperties": False,
            },
        },
    }


GET_CLAIM_TOOL = _tool_definition(
    "get_claim", "Retrieve an authorized CRM claim by claim ID.", "claim_id"
)
GET_CUSTOMER_TOOL = _tool_definition(
    "get_customer", "Retrieve an authorized CRM customer by customer ID.", "customer_id"
)
GET_CASE_TOOL = _tool_definition(
    "get_case", "Retrieve an authorized CRM case by case ID.", "case_id"
)
CRM_TOOLS = [GET_CLAIM_TOOL, GET_CUSTOMER_TOOL, GET_CASE_TOOL]


class GetClaimArguments(BaseModel):
    claim_id: str = Field(pattern=r"^CLM-\d{4}$")


class GetCustomerArguments(BaseModel):
    customer_id: str = Field(pattern=r"^CUST-\d{4}$")


class GetCaseArguments(BaseModel):
    case_id: str = Field(pattern=r"^CASE-\d{4}$")


@dataclass(frozen=True)
class ToolExecutionResult:
    content: str
    evidence_ids: list[str]
    duration_ms: float


class CRMToolExecutor:
    """Executes allow-listed read-only tools using trusted authorization context."""

    def __init__(self, repository: CRMRepository) -> None:
        self.repository = repository

    def execute(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        tenant_id: str,
        role: UserRole,
    ) -> ToolExecutionResult:
        started_at = time.perf_counter()
        content, evidence_ids = self._execute(
            tool_name=tool_name,
            arguments=arguments,
            tenant_id=tenant_id,
            role=role,
        )
        return ToolExecutionResult(
            content=content,
            evidence_ids=evidence_ids,
            duration_ms=(time.perf_counter() - started_at) * 1000,
        )

    def _execute(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        tenant_id: str,
        role: UserRole,
    ) -> tuple[str, list[str]]:
        try:
            if tool_name == "get_claim":
                parsed = GetClaimArguments.model_validate(arguments)
                record = self.repository.get_claim(parsed.claim_id, tenant_id, role)
                record_id = parsed.claim_id
            elif tool_name == "get_customer":
                parsed = GetCustomerArguments.model_validate(arguments)
                record = self.repository.get_customer(parsed.customer_id, tenant_id, role)
                record_id = parsed.customer_id
            elif tool_name == "get_case":
                parsed = GetCaseArguments.model_validate(arguments)
                record = self.repository.get_case(parsed.case_id, tenant_id, role)
                record_id = parsed.case_id
            else:
                return self._error("Tool is not allowed"), []
        except ValidationError:
            return self._error("Invalid tool arguments"), []

        if record is None:
            return self._error("Record not found or not authorized"), []
        return record.model_dump_json(), [record_id]

    @staticmethod
    def _error(message: str) -> str:
        return json.dumps({"error": message})


class CRMToolAgent:
    def __init__(
        self,
        *,
        client: OllamaChatClient,
        repository: CRMRepository,
        settings: Settings | None = None,
    ) -> None:
        self.client = client
        self.settings = settings or get_settings()
        self.executor = CRMToolExecutor(repository)

    def answer(
        self,
        *,
        question: str,
        tenant_id: str,
        role: UserRole,
    ) -> ToolAgentResponse:
        started_at = time.perf_counter()
        messages: list[Any] = [
            {
                "role": "system",
                "content": (
                    "You are a CRM assistant. Use the provided tools for customer, claim, "
                    "and case facts. Never guess missing facts. Tool authorization is final. "
                    "If a tool reports an authorization error, say the information is "
                    "unavailable without revealing whether it exists."
                ),
            },
            {"role": "user", "content": question},
        ]
        responses: list[Any] = []
        tool_names: list[str] = []
        evidence_ids: list[str] = []
        tool_duration_ms = 0.0

        for _step in range(self.settings.llm_max_tool_steps):
            response = self.client.chat(
                model=self.settings.ollama_model,
                messages=messages,
                tools=CRM_TOOLS,
                stream=False,
                think=False,
                options={
                    "temperature": 0,
                    "num_ctx": self.settings.llm_context_window,
                    "num_predict": self.settings.llm_max_output_tokens,
                },
            )
            responses.append(response)
            messages.append(response.message)
            tool_calls = response.message.tool_calls or []

            if not tool_calls:
                return ToolAgentResponse(
                    answer=response.message.content or "I do not have enough information.",
                    tool_names=tool_names,
                    evidence_ids=list(dict.fromkeys(evidence_ids)),
                    metrics=build_ollama_metrics(
                        responses,
                        fallback_model=self.settings.ollama_model,
                        response_latency_ms=(time.perf_counter() - started_at) * 1000,
                        tool_duration_ms=tool_duration_ms,
                    ),
                )

            for tool_call in tool_calls:
                tool_name = tool_call.function.name
                tool_names.append(tool_name)
                result = self.executor.execute(
                    tool_name=tool_name,
                    arguments=dict(tool_call.function.arguments),
                    tenant_id=tenant_id,
                    role=role,
                )
                tool_duration_ms += result.duration_ms
                evidence_ids.extend(result.evidence_ids)
                messages.append(
                    {
                        "role": "tool",
                        "content": result.content,
                        "tool_name": tool_name,
                    }
                )

        raise LLMMaxStepsError(
            f"Agent exceeded the maximum of {self.settings.llm_max_tool_steps} steps"
        )
