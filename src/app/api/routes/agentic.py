"""Phase 6 bounded multi-source agent endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.security import Audit, CurrentUser, Policy, RequestId, require_action

from app.models.agentic import AgenticAnswer, AgenticRequest
from app.models.retrieval import VerifiedRetrievalContext
from app.models.security import Permission
from app.services.agent_executor import AgentExecutionError
from app.services.agentic import AgenticRetrievalService
from app.services.agentic_runtime import get_agentic_service
from app.services.ollama_client import LLMError, LLMRateLimitError, LLMTimeoutError

router = APIRouter(prefix="/api/v1/agentic", tags=["agentic"])

Service = Annotated[AgenticRetrievalService, Depends(get_agentic_service)]


@router.post("/query", response_model=AgenticAnswer)
def query_agentic(
    request: AgenticRequest,
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    service: Service,
) -> AgenticAnswer:
    try:
        require_action(
            user=user,
            action=Permission.AGENTIC_QUERY,
            request_id=request_id,
            policy=policy,
            audit=audit,
            resource_tenant_id=user.active_tenant_id,
        )
        return service.answer(
            question=request.question,
            context=VerifiedRetrievalContext(
                tenant_id=user.active_tenant_id,
                roles=[user.active_role],
                identity_reference=user.user_id,
                request_id=request_id,
            ),
        )
    except (ValueError, AgentExecutionError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The query plan could not be executed safely",
        ) from error
    except LLMRateLimitError as error:
        raise HTTPException(status_code=429, detail="Local inference is busy") from error
    except LLMTimeoutError as error:
        raise HTTPException(status_code=504, detail="Local inference timed out") from error
    except LLMError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The local model could not complete agent planning or generation",
        ) from error
