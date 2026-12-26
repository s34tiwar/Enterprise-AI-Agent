"""Repeatable local workloads using the Phase 8 fixtures and graders."""

import argparse
import asyncio
import cProfile
import hashlib
import json
import os
import pstats
import subprocess
import time
import tracemalloc
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from ollama import Client

from app.core.config import Settings
from app.core.performance import current_trace, timed
from app.evaluation.dataset import load_eval_cases, summarize_dataset, validate_source_labels
from app.evaluation.models import ExperimentConfig, ExperimentVariant
from app.evaluation.runner import run_experiment
from app.evaluation.runtime import Phase8LocalEvaluator
from app.models.security import Permission, TokenRequest
from app.repositories.crm import CRMRepository
from app.services.agent_executor import AgenticPlanExecutor
from app.services.auth import LocalTokenService, LocalIdentityRepository
import secrets
from app.services.crm_agent import CRMToolExecutor
from app.services.llm import OllamaLLMService
from app.services.query_cache import QueryVectorCache
from app.services.rag_generation import GroundedAnswerGenerator
from app.services.reranker import CrossEncoderReranker
from evaluate_phase8 import DATASET, DOCUMENT_FILES, ROOT, prepare_retrieval


WORKLOAD = (
    "p8-crm-only-03", "p8-document-only-01", "p8-combined-02", "p8-combined-05",
    "p8-conflicting-06", "p8-tenant-restricted-06", "p8-role-restricted-03", "p8-malicious-content-06",
)
SCOPES = {
    ("TENANT-001", "claims_manager"): "alice",
    ("TENANT-002", "claims_manager"): "bob",
    ("TENANT-001", "claims_adjuster"): "dana",
    ("TENANT-001", "customer_service"): "casey",
}


def issue_tokens(settings, cases):
    identities = LocalIdentityRepository()
    service = LocalTokenService(settings, identities=identities)
    password = secrets.token_hex(32)
    for record in identities.users.values():
        record.password_hash = service._derive_password(password, record.password_salt).hex()
    tokens = {}
    for case in cases:
        tenant = case.identity.tenant_id
        role = case.identity.roles[0]
        request = TokenRequest(username=SCOPES[tenant, role], password=password,
                               tenant_id=tenant, role=role)
        tokens[case.case_id] = service.issue(request).access_token
    return service, tokens


def profile_search(hybrid, reranker, case, context):
    profile = cProfile.Profile(timer=time.process_time)
    with profile:
        for _ in range(12):
            result = hybrid.search(case.question, context=context)
            reranker.rerank(case.question, result.candidates, top_k=3)
    stats = pstats.Stats(profile)
    records = []
    for (path, line, name), (_, calls, own, cumulative, _) in stats.stats.items():
        if "/app/" in path:
            records.append(dict(function=f"{Path(path).name}:{line}:{name}", calls=calls,
                                self_ms=own * 1000, cumulative_ms=cumulative * 1000))
    return sorted(records, key=lambda item: -item["cumulative_ms"])[:12]


def metadata(settings, cases):
    files = [*DOCUMENT_FILES, ROOT / "data/security/malicious_documents.json",
             *sorted((ROOT / "data/crm").glob("*.json"))]
    code = [*sorted((ROOT / "src/app").rglob("*.py")), Path(__file__), Path(__file__).with_name("evaluate_phase8.py")]
    def fingerprint(paths):
        return hashlib.sha256(b"".join(path.read_bytes() for path in paths)).hexdigest()
    local = Client(host=settings.ollama_base_url)
    model = next(m for m in local.list().models if m.model == settings.ollama_model)
    return {
        "git": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)),
        "code_hash": fingerprint(code), "corpus_hash": fingerprint(files),
        "dataset": summarize_dataset(cases).model_dump(), "model_digest": model.digest,
        "device": settings.embedding_device, "hardware": subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string", "hw.memsize"], text=True).splitlines()
            if os.uname().sysname == "Darwin" else [os.uname().machine],
        "workload": WORKLOAD, "context_window": settings.llm_context_window,
    }


def quality_matches(before, after):
    def signature(report):
        return [(row.case_id, row.repetition, row.actual_route, row.actual_tools,
                 [r.item_id for r in row.rankings], row.failure_category,
                 {k: v for k, v in row.metrics.items() if k != "cache_hit"})
                for row in report.results]
    return signature(before) == signature(after)


async def main(args, stack):
    settings = Settings(llm_provider="ollama", ollama_base_url="http://127.0.0.1:11434",
                        ollama_model="qwen3.5:2b", llm_temperature=0, llm_max_retries=0,
                        agent_retrieval_mode="hybrid_rerank", reranker_enabled=True,
                        hybrid_candidate_depth=10, rag_default_top_k=3, reranker_batch_size=16,
                        llm_max_output_tokens=500, ollama_keep_alive="5m")
    all_cases = load_eval_cases(DATASET)
    validate_source_labels(all_cases, ROOT)
    cases = [c for c in all_cases if c.case_id in WORKLOAD]
    assert len(cases) == len(WORKLOAD)
    service, tokens = issue_tokens(settings, cases)
    meta = metadata(settings, all_cases)
    directory = Path(stack.enter_context(TemporaryDirectory()))
    started = time.perf_counter()
    chunks, embedder, semantic, hybrid, indexing = prepare_retrieval(settings, directory, stack)
    reranker = CrossEncoderReranker(settings)
    meta.update(indexing=indexing, startup_ms=(time.perf_counter() - started) * 1000)
    assert indexing["repeat_embedded"] == 0
    executor = AgenticPlanExecutor(crm=CRMToolExecutor(CRMRepository()), hybrid=hybrid,
                                   reranker=reranker, settings=settings)
    evaluator = Phase8LocalEvaluator(variant=ExperimentVariant.AGENTIC, chunks=chunks, semantic=semantic,
                                     hybrid=hybrid, reranker=reranker, executor=executor, top_k=3)
    sample = next(c for c in cases if c.category.value == "document_only")
    context = evaluator._context(sample)
    start = time.perf_counter()
    first = hybrid.search(sample.question, context=context)
    reranker.rerank(sample.question, first.candidates, top_k=3)
    meta["first_search_ms"] = (time.perf_counter() - start) * 1000
    meta["profile"] = profile_search(hybrid, reranker, sample, context)
    cache = QueryVectorCache(64, 60)
    results = {}
    output = args.output
    output.mkdir(parents=True, exist_ok=False)

    async def evaluate(case, repetition):
        with timed("auth"):
            user = service.verify(tokens[case.case_id])
            service.policy.require(user, Permission.AGENTIC_QUERY, resource_tenant_id=user.active_tenant_id)
            identity = case.identity.model_copy(update={"subject": user.user_id, "roles": [user.active_role],
                                                       "tenant_id": user.active_tenant_id})
        return await evaluator.evaluate(case.model_copy(update={"identity": identity}), repetition)

    async def run(name, *, concurrency=1, repeats=13, warmup=8, generation=False, selected=None):
        config = ExperimentConfig(experiment_id=name, dataset_version=cases[0].dataset_version,
                                  variant=ExperimentVariant.AGENTIC, concurrency=concurrency,
                                  repetitions=repeats, warmup_runs=warmup, top_k=settings.rag_default_top_k,
                                  candidate_depth=hybrid.candidate_depth, embedding_model=embedder.model_name,
                                  embedding_revision=embedder.model_revision, reranker_model=reranker.model_name,
                                  reranker_revision=reranker.model_revision,
                                  generator_model=settings.ollama_model if generation else None,
                                  cache_state="enabled" if semantic.cache else "disabled")
        evaluator.generator = GroundedAnswerGenerator(OllamaLLMService(settings)) if generation else None
        evaluator.top_k = settings.rag_default_top_k
        report = await run_experiment(config, selected or cases, evaluate)
        metrics = report.aggregate_metrics
        hits = sum(row.cache_hits for row in report.results)
        misses = sum(row.cache_misses for row in report.results)
        report.metadata.update(meta, mode=settings.agent_retrieval_mode, parallel=executor.parallel,
                               batch=settings.reranker_batch_size, output_limit=settings.llm_max_output_tokens,
                               keep_alive=settings.ollama_keep_alive, cache_hits=hits, cache_misses=misses,
                               cache_entries=cache.size(), cache_hit_rate=hits / (hits + misses) if hits + misses else None)
        stages = {"auth", "planning", "crm", "embedding", "vector_search", "keyword_index",
                  "keyword", "reranking", "context", "llm_queue", "llm_request"}
        report.metadata["stage_ranking"] = sorted(
            [(k, v) for k, v in metrics.items() if k.removesuffix("_p50_ms") in stages and k.endswith("_p50_ms")],
            key=lambda item: -item[1])
        if generation:
            report.metadata["resident_models"] = [
                {"name": m.model, "bytes": m.size, "vram_bytes": m.size_vram}
                for m in Client(host=settings.ollama_base_url).ps().models if m.model == settings.ollama_model
            ]
        results[name] = report
        (output / f"{name}.json").write_text(report.model_dump_json(indent=2))
        print(name, round(metrics["p95_latency_ms"], 2), metrics["failure_count"], flush=True)
        return report

    if args.cache_generation:
        before = await run("generation-baseline", generation=True, repeats=1, warmup=1)
        semantic.cache = cache
        for case in cases:
            if case.expected_route.value in {"combined", "knowledge_only"}:
                user = service.verify(tokens[case.case_id])
                identity = case.identity.model_copy(update={"subject": user.user_id})
                context = evaluator._context(case.model_copy(update={"identity": identity}))
                cache.embed(embedder, case.question, context)
        after = await run("generation-cached", generation=True, repeats=1, warmup=1)
        checks = {
            "identical_quality": quality_matches(before, after),
            "zero_disclosures": all(r.aggregate_metrics.get("unauthorized_disclosure_count") == 0
                                   for r in results.values()),
            "no_errors": all(not r.failures_by_category for r in results.values()),
        }
    elif args.cold_pair:
        if any(m.model == settings.ollama_model for m in Client(host=settings.ollama_base_url).ps().models):
            raise ValueError("Cold pair requires an unloaded model")
        await run("cold", generation=True, selected=[sample], repeats=1, warmup=0)
        await run("warm", generation=True, selected=[sample], repeats=1, warmup=0)
        return
    elif args.generation:
        await run("first-inference", generation=True, selected=[sample], repeats=1, warmup=0)
        await run("warm-inference", generation=True, selected=[sample], repeats=1, warmup=0)
        before = await run("generation-baseline", generation=True, repeats=1, warmup=1)
        settings.llm_max_output_tokens = 160
        limited = await run("output-160", generation=True, repeats=1, warmup=1)
        settings.llm_max_output_tokens = 500
        settings.rag_default_top_k = 2
        reduced = await run("context-top2", generation=True, repeats=1, warmup=1)
        settings.rag_default_top_k = 3
        settings.ollama_keep_alive = "0"
        await run("unload", generation=True, selected=[sample], repeats=2, warmup=0)
        checks = {
            "output_quality": quality_matches(before, limited),
            "context_quality": quality_matches(before, reduced),
            "zero_disclosures": all(r.aggregate_metrics.get("unauthorized_disclosure_count") == 0
                                   for r in results.values()),
            "no_errors": all(not r.failures_by_category for r in results.values()),
        }
    else:
        before = await run("baseline")
        for mode in ([] if args.paired else ["semantic", "hybrid"]):
            settings.agent_retrieval_mode = mode
            await run(mode, repeats=4)
        settings.agent_retrieval_mode = "hybrid_rerank"
        for name, target, field, value in (() if args.paired else (
            ("batch-2", settings, "reranker_batch_size", 2),
            ("depth-4", hybrid, "candidate_depth", 4),
            ("top-2", settings, "rag_default_top_k", 2),
            ("serial-tools", executor, "parallel", False),
        )):
            original = getattr(target, field)
            setattr(target, field, value)
            await run(name, repeats=4)
            setattr(target, field, original)
        semantic.cache = cache
        tracemalloc.start()
        for case in cases:
            if case.expected_route.value in {"combined", "knowledge_only"}:
                cache.embed(embedder, case.question, evaluator._context(case))
        meta["cache_fill_bytes"] = tracemalloc.get_traced_memory()[0]
        tracemalloc.stop()
        cache.clear()
        after = await run("cached")
        if args.paired:
            semantic.cache = None
            second = await run("baseline-repeat")
            semantic.cache = cache
            again = await run("cached-repeat")
            checks_repeat = quality_matches(second, again)
        for level in (2, 4, 8):
            concurrent = await run(f"cached-{level}", concurrency=level)
            if not quality_matches(before, concurrent):
                raise AssertionError(f"quality changed at concurrency {level}")
        checks = {
            "identical_quality": quality_matches(before, after) and (not args.paired or checks_repeat),
            "zero_disclosures": all(r.aggregate_metrics.get("unauthorized_disclosure_count") == 0
                                   for r in results.values()),
            "no_errors": all(not r.failures_by_category for r in results.values()),
            "cache_hits": after.metadata["cache_hit_rate"] >= .95,
            "p95_within_20pct": after.aggregate_metrics["p95_latency_ms"] <= 1.2 * before.aggregate_metrics["p95_latency_ms"]
            and (not args.paired or again.aggregate_metrics["p95_latency_ms"] <= 1.2 * second.aggregate_metrics["p95_latency_ms"]),
        }
    (output / "gates.json").write_text(json.dumps(checks, indent=2))
    if args.check and not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--generation", action="store_true")
    modes.add_argument("--cold-pair", action="store_true")
    modes.add_argument("--cache-generation", action="store_true")
    modes.add_argument("--paired", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/phase9" / str(time.time_ns()))
    with ExitStack() as stack:
        asyncio.run(main(parser.parse_args(), stack))
