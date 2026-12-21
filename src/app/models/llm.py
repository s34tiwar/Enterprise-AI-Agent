from decimal import Decimal
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field, computed_field, model_validator


StructuredOutput = TypeVar("StructuredOutput", bound=BaseModel)


class LLMMetrics(BaseModel):
    provider: Literal["ollama", "openai"]
    model: str
    model_calls: int = Field(ge=1)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    response_latency_ms: float = Field(ge=0)
    server_duration_ms: float = Field(ge=0)
    load_duration_ms: float = Field(ge=0)
    tool_duration_ms: float = Field(ge=0)
    estimated_api_cost_usd: Decimal = Field(ge=0)

    @computed_field
    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMResponse(BaseModel):
    text: str
    metrics: LLMMetrics


class StructuredLLMResponse(BaseModel, Generic[StructuredOutput]):
    data: StructuredOutput
    metrics: LLMMetrics


class ClaimAnswer(BaseModel):
    answer: str = Field(min_length=1)
    delay_reason: str | None
    next_steps: list[str]
    evidence_ids: list[str]
    insufficient_evidence: bool

    @model_validator(mode="after")
    def evidence_is_required_for_grounded_answers(self) -> "ClaimAnswer":
        if not self.insufficient_evidence and not self.evidence_ids:
            raise ValueError("a grounded answer must contain at least one evidence ID")
        return self


class ToolAgentResponse(BaseModel):
    answer: str
    tool_names: list[str]
    evidence_ids: list[str]
    metrics: LLMMetrics
