"""End-to-end RAG orchestration with independent retrieval and generation."""

import time

from app.core.config import Settings, get_settings
from app.models.rag import RAGAnswer, RAGCitation, RAGMetrics
from app.models.retrieval import VerifiedRetrievalContext
from app.services.rag_context import RAGContextBuilder
from app.services.rag_generation import RAGGenerator
from app.services.rag_retrieval import AuthorizedDocumentRetriever


class RAGService:
    def __init__(
        self,
        *,
        retriever: AuthorizedDocumentRetriever,
        context_builder: RAGContextBuilder,
        generator: RAGGenerator,
        settings: Settings | None = None,
    ) -> None:
        self.retriever = retriever
        self.context_builder = context_builder
        self.generator = generator
        self.settings = settings or get_settings()

    def answer(
        self,
        *,
        question: str,
        context: VerifiedRetrievalContext,
        top_k: int | None = None,
    ) -> RAGAnswer:
        started_at = time.perf_counter()
        selected_top_k = top_k or self.settings.rag_default_top_k
        if selected_top_k > self.settings.rag_max_top_k:
            raise ValueError("top_k exceeds configured maximum")

        retrieval = self.retriever.retrieve(
            question,
            context=context,
            top_k=selected_top_k,
        )
        built = self.context_builder.build(retrieval.results)
        generated = self.generator.generate(question, built.context)

        evidence_by_id = {
            evidence.citation_id: evidence for evidence in built.context.evidence
        }
        citations = [
            RAGCitation(
                citation_id=evidence.citation_id,
                source_type=evidence.source_type,
                chunk_id=evidence.chunk_id,
                source_document_id=evidence.source_document_id,
                record_id=evidence.record_id,
                source_title=evidence.source_title,
                source_uri=evidence.source_uri,
                page_number=evidence.page_number,
                section_path=evidence.section_path,
                source_reference=evidence.source_reference,
            )
            for citation_id in generated.generation.citation_ids
            if (evidence := evidence_by_id.get(citation_id)) is not None
        ]
        return RAGAnswer(
            answer=generated.generation.answer,
            citations=citations,
            insufficient_evidence=generated.generation.insufficient_evidence,
            metrics=RAGMetrics(
                retrieval_ms=retrieval.duration_ms,
                context_building_ms=built.duration_ms,
                generation_ms=generated.duration_ms,
                end_to_end_ms=(time.perf_counter() - started_at) * 1000,
                retrieved_evidence_count=len(retrieval.results),
                included_evidence_count=len(built.context.evidence),
                evidence_token_count=built.context.estimated_tokens,
                context_truncated=built.context.truncated,
                top_k=selected_top_k,
                llm=generated.metrics,
            ),
        )
