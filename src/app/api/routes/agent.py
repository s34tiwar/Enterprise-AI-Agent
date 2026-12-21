"""Permission-aware agent endpoint with safe provider error responses."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.core.config import get_settings
from app.models.api import AgentQueryRequest
from app.models.crm import UserRole
from app.models.llm import ToolAgentResponse
from app.repositories.crm import CRMRepository
from app.services.crm_agent import CRMToolAgent
from app.services.ollama_client import (
    LLMInvalidResponseError,
    LLMMaxStepsError,
    LLMRateLimitError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
    create_ollama_client,
)

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])

TenantId = Annotated[str, Header(alias="X-Tenant-ID", min_length=1)]
Role = Annotated[UserRole, Header(alias="X-User-Role")]


@lru_cache
def get_crm_agent() -> CRMToolAgent:
    settings = get_settings()
    return CRMToolAgent(
        client=create_ollama_client(settings),
        repository=CRMRepository(),
        settings=settings,
    )


Agent = Annotated[CRMToolAgent, Depends(get_crm_agent)]


@router.post("/query", response_model=ToolAgentResponse)
def query_agent(
    request: AgentQueryRequest,
    tenant_id: TenantId,
    role: Role,
    agent: Agent,
) -> ToolAgentResponse:
    try:
        return agent.answer(
            question=request.question,
            tenant_id=tenant_id,
            role=role,
        )
    except LLMTimeoutError as error:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The model request timed out",
        ) from error
    except LLMRateLimitError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="The model is temporarily busy",
        ) from error
    except LLMUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The model service is unavailable",
        ) from error
    except (LLMRequestError, LLMInvalidResponseError, LLMMaxStepsError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The model could not complete the request",
        ) from error
