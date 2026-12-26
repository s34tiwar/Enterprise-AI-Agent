"""Evaluate Phase 6 routing, hybrid retrieval, RRF, and reranking locally."""

import argparse
from app.evaluation.metrics import percentile
import json
import platform
import statistics
import time
from pathlib import Path

from app.core.config import Settings
from app.evaluation.agentic import (
    decomposition_coverage,
    load_agentic_cases,
    ranked_metrics,
    routing_correct,
)
from app.evaluation.rag import (
    RAGCaseEvaluation,
    RAGEvaluationReport,
    evaluate_agentic_answer,
    load_rag_cases,
)
from app.models.document import ChunkingConfig, ChunkingStrategy, EnterpriseDocument, TrustedDocumentMetadata
from app.repositories.document_chunks import DocumentChunkRepository
from app.repositories.crm import CRMRepository
from app.services.agent_executor import AgenticPlanExecutor
from app.services.agentic import AgenticRetrievalService
from app.services.crm_agent import CRMToolExecutor
from app.services.document_ingestion import DocumentIngestionService
from app.services.embedding import SentenceTransformerEmbeddingService
from app.services.embedding_indexer import EmbeddingIndexer
from app.services.hybrid_search import AuthorizedHybridSearch
from app.services.llm import OllamaLLMService
from app.services.qdrant_store import QdrantVectorStore
from app.services.query_planner import LLMQueryPlanner, RuleBasedQueryPlanner
from app.services.rag_retrieval import AuthorizedDocumentRetriever
from app.services.reranker import CrossEncoderReranker
from app.services.evidence_assembler import MultiSourceEvidenceAssembler
from app.services.rag_generation import GroundedAnswerGenerator

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "evaluation" / "phase6_agentic.json"
DOCUMENT_FILES = [
    ROOT / "data" / "documents" / "documents.json",
    ROOT / "data" / "documents" / "phase5_conflicting.json",
]


def mean_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    return {
        key: statistics.mean(row[key] for row in rows)
        for key in ("recall_at_k", "mrr", "ndcg_at_k")
    }


def prepare_index(settings: Settings) -> tuple[DocumentChunkRepository, SentenceTransformerEmbeddingService, QdrantVectorStore]:
    repository = DocumentChunkRepository(ROOT / settings.ingestion_chunk_directory)
    ingestion = DocumentIngestionService(repository, settings)
    chunking = ChunkingConfig(strategy=ChunkingStrategy.RECURSIVE, chunk_size=250, chunk_overlap=40)
    stored_documents = []
    for path in DOCUMENT_FILES:
        for item in json.loads(path.read_text(encoding="utf-8")):
            document = EnterpriseDocument.model_validate(item)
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
    vectors = QdrantVectorStore(
        ROOT / settings.qdrant_path,
        collection_name=settings.qdrant_collection_name,
        dimension=embedder.dimension,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    indexer = EmbeddingIndexer(embedder, vectors)
    for stored in stored_documents:
        indexer.sync_document(stored)
    return repository, embedder, vectors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-llm-planner", action="store_true")
    parser.add_argument("--include-generation", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    repository, embedder, vectors = prepare_index(settings)
    semantic = AuthorizedDocumentRetriever(
        embedder, vectors, score_threshold=settings.rag_min_relevance_score
    )
    hybrid = AuthorizedHybridSearch(
        semantic,
        repository,
        global_tenant_id=settings.retrieval_global_tenant_id,
        candidate_depth=settings.hybrid_candidate_depth,
        rrf_k=settings.hybrid_rrf_k,
    )
    reranker = CrossEncoderReranker(settings)
    cases = load_agentic_cases(DATASET)
    rule_planner = RuleBasedQueryPlanner(settings.agent_max_subqueries)
    planner_reports = []
    planners = [("rules", rule_planner)]
    if args.include_llm_planner:
        planners.append(("llm", LLMQueryPlanner(OllamaLLMService(settings), settings.agent_max_subqueries)))
    for name, planner in planners:
        route_scores = []
        coverage_scores = []
        latencies = []
        failures = []
        for case in cases:
            started = time.perf_counter()
            try:
                outcome = planner.plan(case.question)
            except Exception as error:
                route_scores.append(False)
                coverage_scores.append(0.0)
                latencies.append((time.perf_counter() - started) * 1000)
                failures.append({"case_id": case.case_id, "error_type": type(error).__name__})
                continue
            route_scores.append(routing_correct(case, outcome.plan))
            coverage_scores.append(decomposition_coverage(case, outcome.plan))
            latencies.append(outcome.duration_ms)
        planner_reports.append(
            {
                "planner": name,
                "routing_accuracy": statistics.mean(route_scores),
                "decomposition_coverage": statistics.mean(coverage_scores),
                "plan_validity_rate": 1 - (len(failures) / len(cases)),
                "mean_latency_ms": statistics.mean(latencies),
                "failures": failures,
            }
        )

    document_cases = [case for case in cases if case.relevant_document_ids]
    semantic_metrics = []
    hybrid_metrics = []
    reranked_metrics = []
    semantic_latencies: list[float] = []
    hybrid_latencies: list[float] = []
    rerank_latencies: list[float] = []
    candidate_ablation: dict[int, list[dict[str, float]]] = {3: [], 5: [], 10: []}
    for case in document_cases:
        started = time.perf_counter()
        semantic_results = semantic.retrieve(case.question, context=case.context, top_k=10).results
        semantic_latencies.append((time.perf_counter() - started) * 1000)
        hybrid_result = hybrid.search(case.question, context=case.context)
        hybrid_latencies.append(hybrid_result.duration_ms)
        reranked = reranker.rerank(case.question, hybrid_result.candidates, top_k=10)
        rerank_latencies.append(reranked.duration_ms)
        semantic_metrics.append(ranked_metrics([item.source_document_id for item in semantic_results], case.relevant_document_ids, k=3))
        hybrid_metrics.append(ranked_metrics([item.result.source_document_id for item in hybrid_result.candidates], case.relevant_document_ids, k=3))
        reranked_metrics.append(ranked_metrics([item.result.source_document_id for item in reranked.candidates], case.relevant_document_ids, k=3))
        for depth in candidate_ablation:
            depth_result = reranker.rerank(case.question, hybrid_result.candidates[:depth], top_k=3)
            candidate_ablation[depth].append(
                ranked_metrics(
                    [item.result.source_document_id for item in depth_result.candidates],
                    case.relevant_document_ids,
                    k=3,
                )
            )

    report = {
        "configuration": {
            "dataset_size": len(cases),
            "document_query_count": len(document_cases),
            "embedding_model": embedder.model_name,
            "reranker_model": reranker.model_name,
            "reranker_revision": reranker.model_revision,
            "candidate_depth": settings.hybrid_candidate_depth,
            "rrf_k": settings.hybrid_rrf_k,
            "hardware": {"machine": platform.machine(), "system": platform.system()},
        },
        "planning": planner_reports,
        "retrieval": {
            "semantic_phase5_baseline": mean_metrics(semantic_metrics),
            "hybrid_rrf": mean_metrics(hybrid_metrics),
            "hybrid_cross_encoder": mean_metrics(reranked_metrics),
            "latency_ms": {
                "semantic_p50": statistics.median(semantic_latencies),
                "semantic_p95": percentile(semantic_latencies, 0.95),
                "hybrid_p50": statistics.median(hybrid_latencies),
                "hybrid_p95": percentile(hybrid_latencies, 0.95),
                "reranker_p50": statistics.median(rerank_latencies),
                "reranker_p95": percentile(rerank_latencies, 0.95),
            },
        },
        "candidate_depth_ablation": {
            str(depth): mean_metrics(rows) for depth, rows in candidate_ablation.items()
        },
        "answer_quality_reference": "See docs/phase5-grounded-rag.md; use the agentic endpoint for manual Phase 6 answer review.",
    }
    if args.include_generation:
        llm = OllamaLLMService(settings)
        agentic = AgenticRetrievalService(
            planner=rule_planner,
            executor=AgenticPlanExecutor(
                crm=CRMToolExecutor(CRMRepository(), semantic),
                hybrid=hybrid,
                reranker=reranker,
                settings=settings,
            ),
            assembler=MultiSourceEvidenceAssembler(settings.rag_context_token_budget),
            generator=GroundedAnswerGenerator(llm),
            settings=settings,
        )
        quality_cases = load_rag_cases(ROOT / "data" / "evaluation" / "phase5_rag.json")
        answers = []
        evaluations = []
        generation_failures = []
        for case in quality_cases:
            started = time.perf_counter()
            try:
                answer = agentic.answer(question=case.question, context=case.context)
            except Exception as error:
                generation_failures.append(
                    {"case_id": case.case_id, "error_type": type(error).__name__}
                )
                evaluations.append(
                    RAGCaseEvaluation(
                        case_id=case.case_id,
                        category=case.category,
                        expected_abstention=case.should_abstain,
                        abstained=False,
                        answer_correct=False,
                        citations_valid=False,
                        facts_supported=False,
                        abstention_correct=False,
                        unsupported_answer=True,
                        latency_ms=(time.perf_counter() - started) * 1000,
                    )
                )
                continue
            answers.append(answer)
            evaluations.append(evaluate_agentic_answer(case, answer))
        quality = RAGEvaluationReport(
            system="phase6-agentic",
            cases=evaluations,
        )
        report["answer_quality"] = quality.model_dump(mode="json")
        report["answer_failures"] = generation_failures
        report["answer_runtime"] = {
            "p50_ms": statistics.median(answer.metrics.end_to_end_ms for answer in answers) if answers else 0,
            "p95_ms": percentile([answer.metrics.end_to_end_ms for answer in answers], 0.95),
            "mean_tool_calls": statistics.mean(answer.metrics.tool_calls for answer in answers) if answers else 0,
            "mean_model_calls": statistics.mean(
                answer.metrics.llm.model_calls if answer.metrics.llm else 0 for answer in answers
            ) if answers else 0,
            "mean_tokens": statistics.mean(
                answer.metrics.llm.total_tokens if answer.metrics.llm else 0 for answer in answers
            ) if answers else 0,
        }
    print(json.dumps(report, indent=2))
    vectors.close()


if __name__ == "__main__":
    main()
