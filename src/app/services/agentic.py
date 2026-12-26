"""Phase 6 planner/executor/assembler/generator orchestration."""

import asyncio
import time

from app.core.config import Settings, get_settings
from app.models.agentic import AgenticAnswer, AgenticMetrics
from app.models.rag import RAGCitation
from app.models.retrieval import VerifiedRetrievalContext
from app.services.agent_executor import AgenticPlanExecutor
from app.services.evidence_assembler import MultiSourceEvidenceAssembler
from app.services.query_planner import QueryPlanner
from app.services.rag import RAGService
from app.services.rag_generation import RAGGenerator
from app.services.ollama_client import LLMInvalidResponseError


class AgenticRetrievalService:
    def __init__(
        self,
        *,
        planner: QueryPlanner,
        executor: AgenticPlanExecutor,
        assembler: MultiSourceEvidenceAssembler,
        generator: RAGGenerator,
        fallback: RAGService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.planner = planner
        self.executor = executor
        self.assembler = assembler
        self.generator = generator
        self.fallback = fallback
        self.settings = settings or get_settings()

    def answer(
        self,
        *,
        question: str,
        context: VerifiedRetrievalContext,
    ) -> AgenticAnswer:
        started_at = time.perf_counter()
        try:
            planning = self.planner.plan(question)
        except (ValueError, LLMInvalidResponseError):
            if not self.settings.agent_phase5_fallback_enabled or self.fallback is None:
                raise
            return self._phase5_fallback(question, context, started_at)
        if planning.plan.requires_clarification:
            return AgenticAnswer(
                answer=planning.plan.clarification_question or "Please clarify your question.",
                citations=[],
                insufficient_evidence=True,
                plan=planning.plan,
                trace=[],
                metrics=AgenticMetrics(
                    planning_ms=planning.duration_ms,
                    execution_ms=0,
                    context_ms=0,
                    generation_ms=0,
                    end_to_end_ms=(time.perf_counter() - started_at) * 1000,
                    tool_calls=0,
                    evidence_count=0,
                    evidence_tokens=0,
                    partial_failure=False,
                ),
            )
        execution = asyncio.run(
            self.executor.execute(planning.plan, context=context)
        )
        assembled = self.assembler.assemble(execution.evidence)
        generation = self.generator.generate(question, assembled.context)
        evidence_by_id = {
            item.citation_id: item for item in assembled.context.evidence
        }
        citations = []
        for citation_id in generation.generation.citation_ids:
            item = evidence_by_id[citation_id]
            citations.append(
                RAGCitation(
                    citation_id=citation_id,
                    source_type=item.source_type,
                    chunk_id=item.chunk_id,
                    source_document_id=item.source_document_id,
                    record_id=item.record_id,
                    source_title=item.source_title,
                    source_uri=item.source_uri,
                    page_number=item.page_number,
                    section_path=item.section_path,
                    source_reference=item.source_reference,
                )
            )
        return AgenticAnswer(
            answer=generation.generation.answer,
            citations=citations,
            insufficient_evidence=generation.generation.insufficient_evidence,
            plan=planning.plan,
            trace=execution.trace,
            metrics=AgenticMetrics(
                planning_ms=planning.duration_ms,
                execution_ms=execution.duration_ms,
                context_ms=assembled.duration_ms,
                generation_ms=generation.duration_ms,
                end_to_end_ms=(time.perf_counter() - started_at) * 1000,
                tool_calls=sum(event.status.value != "skipped" and event.tool.value != "no_retrieval"
                               for event in execution.trace),
                evidence_count=len(assembled.context.evidence),
                evidence_tokens=assembled.context.estimated_tokens,
                partial_failure=execution.partial_failure,
                llm=generation.metrics,
            ),
        )

    def _phase5_fallback(
        self,
        question: str,
        context: VerifiedRetrievalContext,
        started_at: float,
    ) -> AgenticAnswer:
        from app.models.agentic import PlannedTool, QueryPlan, RetrievalRoute, Subquery

        assert self.fallback is not None
        response = self.fallback.answer(question=question, context=context)
        plan = QueryPlan(
            route=RetrievalRoute.KNOWLEDGE_ONLY,
            subqueries=[
                Subquery(
                    subquery_id="q1",
                    query=question,
                    tool=PlannedTool.SEARCH_KNOWLEDGE,
                )
            ],
        )
        return AgenticAnswer(
            answer=response.answer,
            citations=response.citations,
            insufficient_evidence=response.insufficient_evidence,
            plan=plan,
            trace=[],
            metrics=AgenticMetrics(
                planning_ms=0,
                execution_ms=response.metrics.retrieval_ms,
                context_ms=response.metrics.context_building_ms,
                generation_ms=response.metrics.generation_ms,
                end_to_end_ms=(time.perf_counter() - started_at) * 1000,
                tool_calls=1,
                evidence_count=response.metrics.included_evidence_count,
                evidence_tokens=response.metrics.evidence_token_count,
                partial_failure=True,
                llm=response.metrics.llm,
            ),
        )
