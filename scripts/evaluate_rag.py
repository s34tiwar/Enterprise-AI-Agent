"""Run local Phase 5 RAG quality and latency evaluation (no paid APIs)."""

import argparse
import json
import platform
import statistics
import time
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.evaluation.rag import (
    RAGEvaluationReport,
    evaluate_llm_only_answer,
    evaluate_rag_answer,
    load_rag_cases,
)
from app.models.document import ChunkingConfig, ChunkingStrategy, EnterpriseDocument, TrustedDocumentMetadata
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_ingestion import DocumentIngestionService
from app.services.embedding import SentenceTransformerEmbeddingService
from app.services.embedding_indexer import EmbeddingIndexer
from app.services.llm import OllamaLLMService
from app.services.qdrant_store import QdrantVectorStore
from app.services.rag import RAGService
from app.services.rag_context import RAGContextBuilder
from app.services.rag_generation import GroundedAnswerGenerator
from app.services.rag_retrieval import AuthorizedDocumentRetriever

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "evaluation" / "phase5_rag.json"
DOCUMENT_FILES = [
    ROOT / "data" / "documents" / "documents.json",
    ROOT / "data" / "documents" / "phase5_conflicting.json",
]


class LLMOnlyOutput(BaseModel):
    answer: str = Field(min_length=1)
    insufficient_evidence: bool


def percentile(values: list[float], percentage: float) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) * percentage) + 0.9999) - 1))
    return ordered[index]


def load_documents() -> list[EnterpriseDocument]:
    documents = []
    for path in DOCUMENT_FILES:
        documents.extend(
            EnterpriseDocument.model_validate(item)
            for item in json.loads(path.read_text(encoding="utf-8"))
        )
    return documents


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-k", type=int, nargs="+", default=[1, 3, 5])
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--skip-llm-only", action="store_true")
    args = parser.parse_args()
    settings = Settings()

    repository = DocumentChunkRepository(ROOT / settings.ingestion_chunk_directory)
    ingestion = DocumentIngestionService(repository, settings)
    chunking = ChunkingConfig(
        strategy=ChunkingStrategy.RECURSIVE,
        chunk_size=250,
        chunk_overlap=40,
    )
    stored_documents = []
    for document in load_documents():
        ingestion.ingest_document(
            metadata=TrustedDocumentMetadata.from_enterprise_document(document),
            filename=f"{document.document_id}.txt",
            content=document.content.encode(),
            chunking=chunking,
        )
        stored = repository.load(document.tenant_id, document.document_id)
        if stored:
            stored_documents.append(stored)

    embedder = SentenceTransformerEmbeddingService(settings)
    vector_store = QdrantVectorStore(
        ROOT / settings.qdrant_path,
        collection_name=settings.qdrant_collection_name,
        dimension=embedder.dimension,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    indexer = EmbeddingIndexer(embedder, vector_store)
    indexing = [indexer.sync_document(stored) for stored in stored_documents]
    llm = OllamaLLMService(settings)
    service = RAGService(
        retriever=AuthorizedDocumentRetriever(
            embedder,
            vector_store,
            score_threshold=settings.rag_min_relevance_score,
        ),
        context_builder=RAGContextBuilder(settings.rag_context_token_budget),
        generator=GroundedAnswerGenerator(llm),
        settings=settings,
    )
    cases = load_rag_cases(DATASET)
    top_k_reports = []
    for top_k in args.top_k:
        evaluations = []
        stage_metrics = []
        for _ in range(args.repetitions):
            for case in cases:
                response = service.answer(
                    question=case.question,
                    context=case.context,
                    top_k=top_k,
                )
                evaluations.append(evaluate_rag_answer(case, response))
                stage_metrics.append(response.metrics)
        quality = RAGEvaluationReport(
            system=f"rag-top-{top_k}",
            cases=evaluations,
        )
        end_to_end = [item.end_to_end_ms for item in stage_metrics]
        top_k_reports.append(
            {
                "top_k": top_k,
                "quality": quality.model_dump(mode="json"),
                "latency": {
                    "p50_ms": statistics.median(end_to_end),
                    "p95_ms": percentile(end_to_end, 0.95),
                    "retrieval_mean_ms": statistics.mean(item.retrieval_ms for item in stage_metrics),
                    "context_mean_ms": statistics.mean(item.context_building_ms for item in stage_metrics),
                    "generation_mean_ms": statistics.mean(item.generation_ms for item in stage_metrics),
                },
                "context": {
                    "mean_evidence_tokens": statistics.mean(item.evidence_token_count for item in stage_metrics),
                    "truncated_requests": sum(item.context_truncated for item in stage_metrics),
                },
            }
        )

    baseline_report = None
    if not args.skip_llm_only:
        baseline_cases = []
        for case in cases:
            started_at = time.perf_counter()
            response = llm.generate_structured(
                system_prompt=(
                    "Answer from your own model knowledge. If unsure, state that evidence is insufficient."
                ),
                user_prompt=case.question,
                response_model=LLMOnlyOutput,
            )
            baseline_cases.append(
                evaluate_llm_only_answer(
                    case,
                    answer=response.data.answer,
                    abstained=response.data.insufficient_evidence,
                    latency_ms=(time.perf_counter() - started_at) * 1000,
                )
            )
        baseline_report = RAGEvaluationReport(
            system="llm-only-no-evidence",
            cases=baseline_cases,
        ).model_dump(mode="json")

    output = {
        "configuration": {
            "model": settings.ollama_model,
            "embedding_model": embedder.model_name,
            "embedding_revision": embedder.model_revision,
            "vector_dimension": embedder.dimension,
            "dataset_size": len(cases),
            "indexed_chunks": vector_store.count(),
            "context_token_budget": settings.rag_context_token_budget,
            "minimum_relevance_score": settings.rag_min_relevance_score,
            "top_k_values": args.top_k,
            "repetitions": args.repetitions,
            "model_warm_up_state": "not controlled; inspect load_duration_ms in response metrics",
            "hardware": {
                "machine": platform.machine(),
                "processor": platform.processor() or "Apple Silicon",
                "system": platform.system(),
            },
        },
        "indexing": [item.model_dump(mode="json") for item in indexing],
        "rag": top_k_reports,
        "llm_only": baseline_report,
        "manual_review_required": [
            evaluation.case_id
            for report in top_k_reports
            for evaluation in RAGEvaluationReport.model_validate(report["quality"]).cases
            if not evaluation.answer_correct
        ],
    }
    print(json.dumps(output, indent=2))
    vector_store.close()


if __name__ == "__main__":
    main()
