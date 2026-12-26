"""Permission-aware grounded document question-answering endpoint."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.security import Audit, CurrentUser, Policy, RequestId, require_action

from app.core.config import get_settings
from app.models.rag import RAGAnswer, RAGRequest
from app.models.retrieval import VerifiedRetrievalContext
from app.models.security import Permission
from app.services.llm import OllamaLLMService
from app.services.ollama_client import (
    LLMInvalidResponseError,
    LLMRateLimitError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.services.rag import RAGService
from app.services.rag_context import RAGContextBuilder
from app.services.rag_generation import GroundedAnswerGenerator
from app.services.rag_retrieval import DocumentRetrievalError
from app.services.retrieval_runtime import get_authorized_document_retriever

router = APIRouter(prefix="/api/v1/rag", tags=["rag"])

@lru_cache
def get_rag_service() -> RAGService:
    settings = get_settings()
    return RAGService(
        retriever=get_authorized_document_retriever(),
        context_builder=RAGContextBuilder(settings.rag_context_token_budget),
        generator=GroundedAnswerGenerator(OllamaLLMService(settings)),
        settings=settings,
    )


Service = Annotated[RAGService, Depends(get_rag_service)]


@router.post("/ask", response_model=RAGAnswer)
def ask_rag(
    request: RAGRequest,
    user: CurrentUser,
    request_id: RequestId,
    policy: Policy,
    audit: Audit,
    service: Service,
) -> RAGAnswer:
    try:
        require_action(
            user=user,
            action=Permission.RAG_QUERY,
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
            top_k=request.top_k,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid RAG request configuration",
        ) from error
    except DocumentRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authorized document retrieval is unavailable",
        ) from error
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
    except (LLMRequestError, LLMInvalidResponseError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The model could not produce a grounded answer",
        ) from error
