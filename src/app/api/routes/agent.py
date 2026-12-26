"""Permission-aware agent endpoint with safe provider error responses."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.security import Audit, CurrentUser, Policy, RequestId, require_action

from app.core.config import get_settings
from app.models.api import AgentQueryRequest
from app.models.llm import ToolAgentResponse
from app.models.security import Permission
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
from app.services.rag_retrieval import DocumentRetrievalError
from app.services.retrieval_runtime import get_authorized_document_retriever

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])

@lru_cache
def get_crm_agent() -> CRMToolAgent:
    settings = get_settings()
    return CRMToolAgent(
        client=create_ollama_client(settings),
        repository=CRMRepository(),
        knowledge_retriever=get_authorized_document_retriever(),
        settings=settings,
    )


Agent = Annotated[CRMToolAgent, Depends(get_crm_agent)]


@router.post("/query", response_model=ToolAgentResponse)
def query_agent(
    request: AgentQueryRequest,
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    agent: Agent,
) -> ToolAgentResponse:
    try:
        require_action(
            user=user,
            action=Permission.AGENT_QUERY,
            request_id=request_id,
            policy=policy,
            audit=audit,
            resource_tenant_id=user.active_tenant_id,
        )
        return agent.answer(
            question=request.question,
            tenant_id=user.active_tenant_id,
            role=user.active_role,
            identity_reference=user.user_id,
            request_id=request_id,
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
    except DocumentRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authorized document retrieval is unavailable",
        ) from error
    except (LLMRequestError, LLMInvalidResponseError, LLMMaxStepsError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The model could not complete the request",
        ) from error
