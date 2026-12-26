"""Cached Phase 6 runtime components for the single-process demo."""

from functools import lru_cache
from app.core.performance import single_init

from app.core.config import get_settings
from app.repositories.crm import CRMRepository
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.agent_executor import AgenticPlanExecutor
from app.services.agentic import AgenticRetrievalService
from app.services.crm_agent import CRMToolExecutor
from app.services.evidence_assembler import MultiSourceEvidenceAssembler
from app.services.hybrid_search import AuthorizedHybridSearch
from app.services.llm import OllamaLLMService
from app.services.query_planner import LLMQueryPlanner, RuleBasedQueryPlanner
from app.services.rag_generation import GroundedAnswerGenerator
from app.services.rag import RAGService
from app.services.rag_context import RAGContextBuilder
from app.services.reranker import CrossEncoderReranker
from app.services.retrieval_runtime import get_authorized_document_retriever


@single_init
@lru_cache
def get_agentic_service() -> AgenticRetrievalService:
    settings = get_settings()
    llm = OllamaLLMService(settings)
    planner = (
        LLMQueryPlanner(llm, settings.agent_max_subqueries)
        if settings.agent_planner_mode == "llm"
        else RuleBasedQueryPlanner(settings.agent_max_subqueries)
    )
    semantic = get_authorized_document_retriever()
    hybrid = AuthorizedHybridSearch(
        semantic,
        DocumentChunkRepository(settings.ingestion_chunk_directory),
        global_tenant_id=settings.retrieval_global_tenant_id,
        candidate_depth=settings.hybrid_candidate_depth,
        rrf_k=settings.hybrid_rrf_k,
    )
    reranker = (CrossEncoderReranker(settings)
                if settings.reranker_enabled and settings.agent_retrieval_mode == "hybrid_rerank" else None)
    executor = AgenticPlanExecutor(
        crm=CRMToolExecutor(CRMRepository(), semantic),
        hybrid=hybrid,
        reranker=reranker,
        settings=settings,
    )
    generator = GroundedAnswerGenerator(llm)
    fallback = RAGService(
        retriever=semantic,
        context_builder=RAGContextBuilder(settings.rag_context_token_budget),
        generator=generator,
        settings=settings,
    )
    return AgenticRetrievalService(
        planner=planner,
        executor=executor,
        assembler=MultiSourceEvidenceAssembler(settings.rag_context_token_budget),
        generator=generator,
        fallback=fallback,
        settings=settings,
    )
