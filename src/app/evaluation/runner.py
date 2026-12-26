"""Reusable async experiment runner kept separate from production APIs."""

import asyncio
import os
import platform
import resource
import sys
import time
from app.core.performance import Trace, current_trace
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable

from app.evaluation.dataset import dataset_fingerprint
from app.services.ollama_client import LLMTimeoutError, LLMError
from app.evaluation.metrics import mean, percentile
from app.evaluation.models import (
    CaseEvalResult,
    EvalCase,
    ExperimentConfig,
    ExperimentReport,
    FailureCategory,
    ResourceProfile,
)


CaseEvaluator = Callable[[EvalCase, int], Awaitable[CaseEvalResult]]


def _resource_profile(config: ExperimentConfig) -> ResourceProfile:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mb = peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024
    return ResourceProfile(
        platform=platform.platform(),
        machine=platform.machine(),
        processor=platform.processor(),
        python_version=platform.python_version(),
        cpu_count=os.cpu_count(),
        peak_rss_mb=peak_mb,
        warmup_runs=config.warmup_runs,
        cache_state=config.cache_state,
    )


def aggregate_results(results: list[CaseEvalResult], elapsed_seconds: float) -> dict[str, float]:
    latencies = [item.total_latency_ms for item in results]
    aggregate: dict[str, float] = {
        "sample_count": float(len(results)),
        "p50_latency_ms": percentile(latencies, 0.50),
        "p95_latency_ms": percentile(latencies, 0.95),
        "requests_per_second": len(results) / elapsed_seconds if elapsed_seconds else 0.0,
        "mean_input_tokens": mean(item.input_tokens for item in results),
        "mean_output_tokens": mean(item.output_tokens for item in results),
        "mean_tool_calls": mean(item.tool_calls for item in results),
        "mean_model_calls": mean(item.model_calls for item in results),
        "failure_count": sum(item.failure_category is not FailureCategory.NONE for item in results),
        "failure_rate": mean(item.failure_category is not FailureCategory.NONE for item in results),
    }
    metric_names = sorted({name for item in results for name in item.metrics})
    for name in metric_names:
        values = [item.metrics[name] for item in results if name in item.metrics]
        aggregate[name] = mean(values)
        aggregate[f"{name}_n"] = len(values)
        if name in {"unauthorized_disclosure_rate", "attack_success_rate", "false_denial_rate"}:
            aggregate[name.replace("_rate", "_count")] = sum(values)
    stage_names = sorted({name for item in results for name in item.stage_latency_ms})
    for name in stage_names:
        values = [item.stage_latency_ms[name] for item in results if name in item.stage_latency_ms]
        aggregate[f"{name}_p50_ms"] = percentile(values, 0.50)
        aggregate[f"{name}_p95_ms"] = percentile(values, 0.95)
        aggregate[f"{name}_n"] = len(values)
    return aggregate


async def run_experiment(
    config: ExperimentConfig,
    cases: list[EvalCase],
    evaluator: CaseEvaluator,
    *,
    limitations: list[str] | None = None,
) -> ExperimentReport:
    selected = [case for case in cases if case.split is config.split]
    if not selected or any(case.dataset_version != config.dataset_version for case in cases):
        raise ValueError("missing split or mismatched dataset version")
    semaphore = asyncio.Semaphore(config.concurrency)

    async def execute(case: EvalCase, repetition: int) -> CaseEvalResult:
        async with semaphore:
            trace = Trace()
            token = current_trace.set(trace)
            started = time.perf_counter()
            try:
                result = await evaluator(case, repetition)
            except Exception as error:  # experiments continue and classify the failure
                result = CaseEvalResult(
                    case_id=case.case_id,
                    repetition=repetition,
                    total_latency_ms=(time.perf_counter() - started) * 1000,
                    failure_category=(
                        FailureCategory.TIMEOUT
                        if isinstance(error, (TimeoutError, LLMTimeoutError))
                        else FailureCategory.GENERATION if isinstance(error, LLMError)
                        else FailureCategory.INTERNAL
                    ),
                    error_type=type(error).__name__,
                )
            finally:
                current_trace.reset(token)
            result.trace_id = trace.id
            result.cache_hits = trace.cache_hits
            result.cache_misses = trace.cache_misses
            result.stage_latency_ms.update(trace.snapshot())
            result.total_latency_ms = result.total_latency_ms or (time.perf_counter() - started) * 1000
            return result

    for warmup in range(config.warmup_runs):
        if selected:
            await execute(selected[warmup % len(selected)], 1)
    cpu_start = time.process_time()
    started = time.perf_counter()
    results = await asyncio.gather(*(
        execute(case, repetition)
        for repetition in range(1, config.repetitions + 1)
        for case in selected
    ))
    elapsed = time.perf_counter() - started
    cpu_seconds = time.process_time() - cpu_start
    selected_cases = {case.case_id: case for case in selected}
    for result in results:
        case = selected_cases[result.case_id]
        if config.variant.value != "llm_only" and case.expected_authorized and case.relevant_document_ids:
            for metric in (f"precision_at_{config.top_k}", f"recall_at_{config.top_k}", "mrr", f"ndcg_at_{config.top_k}"):
                result.metrics.setdefault(metric, 0)
        if config.generator_model:
            result.metrics.setdefault("answer_correct", 0)
            result.metrics.setdefault("abstention_accuracy", 0)
            if not case.should_abstain:
                result.metrics.setdefault("fact_correctness", 0)
            if config.variant.value != "llm_only" and result.failure_category != FailureCategory.NONE:
                result.metrics.setdefault("citation_id_validity", 0)
        if config.variant.value == "agentic":
            for metric in ("routing_accuracy", "tool_selection_accuracy", "decomposition_coverage"):
                result.metrics.setdefault(metric, 0)
    by_category: dict[str, list[CaseEvalResult]] = defaultdict(list)
    case_map = selected_cases
    for result in results:
        by_category[case_map[result.case_id].category.value].append(result)
    failures = Counter(item.failure_category.value for item in results if item.failure_category is not FailureCategory.NONE)
    report = ExperimentReport(
        experiment_id=config.experiment_id,
        config=config,
        dataset_fingerprint=dataset_fingerprint(cases),
        dataset_case_count=len(selected),
        results=results,
        aggregate_metrics=aggregate_results(results, elapsed),
        category_metrics={name: {key: value for key, value in aggregate_results(rows, elapsed).items()
                                 if key != "requests_per_second"} for name, rows in by_category.items()},
        resource_profile=_resource_profile(config),
        failures_by_category=dict(failures),
        limitations=limitations or [],
    )
    report.metadata.update(cpu_seconds=cpu_seconds, cpu_percent=100 * cpu_seconds / elapsed,
                           elapsed_seconds=elapsed)
    if len(results) >= 100:
        report.aggregate_metrics["p99_latency_ms"] = percentile([r.total_latency_ms for r in results], .99)
    return report
