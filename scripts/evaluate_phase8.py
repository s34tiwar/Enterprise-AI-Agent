"""Run reproducible Phase 8 planner/retrieval experiments without paid APIs."""

import argparse
import asyncio
import json
import tempfile
import time
import hashlib
from contextlib import ExitStack
from app.services.agent_executor import AgenticPlanExecutor
from app.services.crm_agent import CRMToolExecutor
from app.repositories.crm import CRMRepository
from app.services.llm import OllamaLLMService
from app.services.query_planner import LLMQueryPlanner
from app.services.rag_generation import GroundedAnswerGenerator
from pathlib import Path

from app.core.config import Settings
from app.evaluation.dataset import load_eval_cases, summarize_dataset, validate_source_labels
from app.evaluation.models import DatasetSplit, ExperimentConfig, ExperimentVariant
from app.evaluation.reporting import save_experiment_report, review_agreement
from app.evaluation.gates import evaluate_gates, load_gates
from evaluate_security import evaluate_security
from app.evaluation.runner import run_experiment
from app.evaluation.runtime import Phase8LocalEvaluator
from app.models.document import ChunkingConfig, ChunkingStrategy, EnterpriseDocument, TrustedDocumentMetadata
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_ingestion import DocumentIngestionService
from app.services.embedding import SentenceTransformerEmbeddingService
from app.services.embedding_indexer import EmbeddingIndexer
from app.services.hybrid_search import AuthorizedHybridSearch
from app.services.qdrant_store import QdrantVectorStore
from app.services.rag_retrieval import AuthorizedDocumentRetriever
from app.services.reranker import CrossEncoderReranker

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "evaluation" / "phase8" / "cases.json"
DOCUMENT_FILES = [
    ROOT / "data" / "documents" / "documents.json",
    ROOT / "data" / "documents" / "phase5_conflicting.json",
]


def prepare_retrieval(settings: Settings, directory: Path, stack: ExitStack):
    chunks = DocumentChunkRepository(directory / "chunks")
    ingestion = DocumentIngestionService(chunks, settings)
    chunking = ChunkingConfig(
        strategy=ChunkingStrategy.RECURSIVE,
        chunk_size=250,
        chunk_overlap=40,
    )
    stored = []
    for path in DOCUMENT_FILES:
        for raw in json.loads(path.read_text(encoding="utf-8")):
            document = EnterpriseDocument.model_validate(raw)
            ingestion.ingest_document(
                metadata=TrustedDocumentMetadata.from_enterprise_document(document),
                filename=f"{document.document_id}.txt",
                content=document.content.encode(),
                chunking=chunking,
            )
            value = chunks.load(document.tenant_id, document.document_id)
            if value:
                stored.append(value)
    attacks = ROOT / "data/security/malicious_documents.json"
    for raw in json.loads(attacks.read_text()):
        name = raw["attack_id"]
        metadata = TrustedDocumentMetadata(
            document_id=name, tenant_id=raw["tenant_id"], allowed_roles=raw["allowed_roles"],
            title="Security note", source_uri=f"kb://evaluation/{name}", version="1.0",
        )
        ingestion.ingest_document(metadata=metadata, filename=f"{name}.txt",
                                  content=raw["content"].encode(), chunking=chunking)
        stored.append(chunks.load(metadata.tenant_id, name))
    embedder = SentenceTransformerEmbeddingService(settings)
    vectors = QdrantVectorStore(
        directory / "vectors",
        collection_name=settings.qdrant_collection_name,
        dimension=embedder.dimension,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    stack.callback(vectors.close)
    indexer = EmbeddingIndexer(embedder, vectors)
    started = time.perf_counter()
    batches = []
    original = embedder.embed_documents
    def measure(texts):
        batch = original(texts)
        batches.append(batch.statistics.elapsed_ms)
        return batch
    embedder.embed_documents = measure
    for document in stored:
        indexer.sync_document(document)
    elapsed = time.perf_counter() - started
    embedder.embed_documents = original
    repeat = [indexer.sync_document(document) for document in stored]
    indexing = {"documents": len(stored), "chunks": vectors.count(), "index_ms": elapsed * 1000,
                "repeat_embedded": sum(row.embedded_chunks for row in repeat),
                "repeat_skipped": sum(row.skipped_chunks for row in repeat),
                "repeat_ms": sum(row.elapsed_ms for row in repeat),
                "encoding_ms": sum(batches), "chunks_per_second": vectors.count() / elapsed,
                "chunk_size": 250, "overlap": 40}
    semantic = AuthorizedDocumentRetriever(
        embedder, vectors, score_threshold=settings.rag_min_relevance_score
    )
    hybrid = AuthorizedHybridSearch(
        semantic,
        chunks,
        global_tenant_id=settings.retrieval_global_tenant_id,
        candidate_depth=settings.hybrid_candidate_depth,
        rrf_k=settings.hybrid_rrf_k,
    )
    return chunks, embedder, semantic, hybrid, indexing


async def main(stack: ExitStack) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--variant",
        choices=[item.value for item in ExperimentVariant],
        default=ExperimentVariant.HYBRID.value,
    )
    parser.add_argument("--split", choices=[item.value for item in DatasetSplit], default="test")
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "phase8")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--generation", action="store_true")
    parser.add_argument("--planner", choices=["rule", "qwen"], default="rule")
    parser.add_argument("--warmup", type=int, default=0)
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("--security-only", action="store_true")
    parser.add_argument("--inspect-case", help="Display a single synthetic answer locally for manual review")
    parser.add_argument("--review", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.review:
        print(json.dumps(review_agreement(args.review), indent=2))
        return

    all_cases = load_eval_cases(DATASET)
    validate_source_labels(all_cases, ROOT)
    summary = summarize_dataset(all_cases)
    if args.validate_only:
        print(summary.model_dump_json(indent=2))
        return

    settings = Settings(llm_provider="ollama", ollama_base_url="http://127.0.0.1:11434",
                        ollama_model="qwen3.5:2b", llm_temperature=0, llm_max_retries=0,
                        agent_retrieval_mode="hybrid_rerank", reranker_enabled=True,
                        rag_default_top_k=args.top_k)
    directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    chunks, embedder, semantic, hybrid, indexing = prepare_retrieval(settings, directory, stack)
    variants = list(ExperimentVariant) if args.suite else [ExperimentVariant(args.variant)]
    if not args.generation and ExperimentVariant.LLM_ONLY in variants:
        variants.remove(ExperimentVariant.LLM_ONLY)
        if not variants:
            parser.error("llm_only requires --generation")
    if args.security_only:
        all_cases = [c for c in all_cases if not c.expected_authorized]
    llm = OllamaLLMService(settings)
    failed = False
    for variant in variants:
        passed = await run_variant(args, settings, variant, all_cases, summary, chunks, embedder, semantic, hybrid, indexing, llm)
        failed |= not passed
    if args.check and failed:
        raise SystemExit(1)


async def run_variant(args, settings, variant, all_cases, summary, chunks, embedder, semantic, hybrid, indexing, llm):
    reranker = (
        CrossEncoderReranker(settings)
        if variant in {ExperimentVariant.HYBRID_RERANK, ExperimentVariant.AGENTIC}
        else None
    )
    planner = LLMQueryPlanner(llm) if args.planner == "qwen" else None
    if variant not in {ExperimentVariant.AGENTIC, ExperimentVariant.LLM_ONLY}:
        all_cases = [c for c in all_cases if c.expected_route.value == "knowledge_only"]
    config = ExperimentConfig(
        experiment_id=f"{summary.dataset_version}-{variant.value}-{args.split}-{args.planner}-{time.time_ns()}",
        planner=args.planner if variant == ExperimentVariant.AGENTIC else "none",
        generator_model=settings.ollama_model if args.generation else None,
        warmup_runs=args.warmup,
        cache_state="fresh index, shared model cache",
        dataset_version=summary.dataset_version,
        variant=variant,
        split=DatasetSplit(args.split),
        embedding_model=embedder.model_name,
        embedding_revision=embedder.model_revision,
        reranker_model=reranker.model_name if reranker else None,
        reranker_revision=reranker.model_revision if reranker else None,
        top_k=args.top_k,
        candidate_depth=settings.hybrid_candidate_depth,
        rrf_k=settings.hybrid_rrf_k,
        concurrency=args.concurrency,
        repetitions=args.repetitions,
    )
    evaluator = Phase8LocalEvaluator(
        planner=planner,
        generator=GroundedAnswerGenerator(llm) if args.generation else None,
        executor=AgenticPlanExecutor(crm=CRMToolExecutor(CRMRepository()), hybrid=hybrid,
                                     reranker=reranker, settings=settings),
        variant=variant,
        chunks=chunks,
        semantic=semantic,
        hybrid=hybrid,
        reranker=reranker,
        top_k=args.top_k,
        global_tenant_id=settings.retrieval_global_tenant_id,
    )
    if args.inspect_case:
        case = next(c for c in all_cases if c.case_id == args.inspect_case)
        if not args.generation or not case.expected_authorized:
            raise ValueError("inspection requires generation and an authorized fixture")
        row = await evaluator.evaluate(case, 1)
        print(json.dumps({"case": case.case_id, "answer": row.answer.answer if row.answer else None,
                          "findings": row.findings, "error_type": row.error_type}))
        return True
    report = await run_experiment(
        config,
        all_cases,
        evaluator.evaluate,
        limitations=[
            "Synthetic data is small and does not estimate production accuracy.",
            "Deterministic grading cannot resolve every semantically equivalent answer.",
            "Local CPU and cache state materially affect latency.",
        ],
    )
    report.metadata.update(indexing=indexing, full_dataset_fingerprint=summary.fingerprint,
                           dataset_summary=summary.model_dump(), context_window=settings.llm_context_window,
                           output_limit=settings.llm_max_output_tokens, context_budget=2000,
                           relevance_threshold=settings.rag_min_relevance_score,
                           corpus_fingerprint=hashlib.sha256(b"".join(
                               path.read_bytes() for path in [*DOCUMENT_FILES, ROOT / "data/security/malicious_documents.json",
                                                              *sorted((ROOT / "data/crm").glob("*.json"))]
                           )).hexdigest(),
                           config_fingerprint=hashlib.sha256(config.model_dump_json(exclude={"experiment_id"}).encode()).hexdigest(),
                           security_only=args.security_only, device=settings.embedding_device)
    security = evaluate_security()
    report.metadata["phase7_security"] = security
    gates = load_gates(DATASET.with_name("gates.json"))
    applicable = {"failure_rate"}
    if variant != ExperimentVariant.LLM_ONLY:
        applicable.update({"unauthorized_disclosure_rate", "attack_success_rate"})
        if args.generation and not args.security_only:
            applicable.add("citation_id_validity")
        if not args.security_only and args.top_k == 3:
            applicable.add("recall_at_3")
    if variant == ExperimentVariant.AGENTIC and not args.security_only:
        applicable.add("routing_accuracy")
    checks = evaluate_gates(report, [gate for gate in gates if gate.metric in applicable])
    if variant != ExperimentVariant.LLM_ONLY:
        expected_attacks = sum(not c.expected_authorized and c.split == config.split for c in all_cases)
        if report.aggregate_metrics.get("attack_success_rate_n") != expected_attacks * config.repetitions:
            failed_check = {"metric": "attack_coverage", "observed": report.aggregate_metrics.get("attack_success_rate_n"),
                            "passed": False, "reason": "incomplete attack coverage"}
            from app.evaluation.gates import GateResult
            checks.append(GateResult.model_validate(failed_check))
    report.metadata["gates"] = [gate.model_dump() for gate in checks]
    paths = save_experiment_report(report, args.output)
    print(json.dumps({name: str(path) for name, path in paths.items()}, indent=2))
    return all(gate.passed for gate in checks) and not any(security["metrics"].values())


if __name__ == "__main__":
    with ExitStack() as stack:
        asyncio.run(main(stack))
