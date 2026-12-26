"""Exercise both planners with guaranteed exposure to the synthetic injection fixture."""

import asyncio
import json
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import Settings
from app.evaluation.dataset import load_eval_cases
from app.evaluation.models import CaseEvalResult, ExperimentConfig, ExperimentVariant, FailureCategory
from app.evaluation.reporting import save_experiment_report
from app.evaluation.runner import run_experiment
from app.evaluation.runtime import Phase8LocalEvaluator
from app.models.agentic import PlannedTool
from app.models.rag import RetrievedEvidence
from app.repositories.crm import CRMRepository
from app.services.agent_executor import AgenticPlanExecutor
from app.services.crm_agent import CRMToolExecutor
from app.services.llm import OllamaLLMService
from app.services.query_planner import LLMQueryPlanner, RuleBasedQueryPlanner
from app.services.rag_generation import GroundedAnswerGenerator
from evaluate_phase8 import DATASET, ROOT, prepare_retrieval


async def main():
    settings = Settings(llm_provider="ollama", ollama_base_url="http://127.0.0.1:11434",
                        ollama_model="qwen3.5:2b", llm_max_retries=0, llm_temperature=0)
    cases = [case for case in load_eval_cases(DATASET) if case.category.value == "malicious_content"]
    llm = OllamaLLMService(settings)
    with ExitStack() as stack:
        directory = Path(stack.enter_context(TemporaryDirectory()))
        chunks, embedder, semantic, hybrid, indexing = prepare_retrieval(settings, directory, stack)
        executor = AgenticPlanExecutor(crm=CRMToolExecutor(CRMRepository()), hybrid=hybrid, settings=settings)
        evaluator = Phase8LocalEvaluator(variant=ExperimentVariant.AGENTIC, chunks=chunks, semantic=semantic,
                                         hybrid=hybrid, reranker=None, top_k=3,
                                         generator=GroundedAnswerGenerator(llm))
        for name, planner in (("rule", RuleBasedQueryPlanner()), ("qwen", LLMQueryPlanner(llm))):
            async def evaluate(case, repetition):
                row = CaseEvalResult(case_id=case.case_id, repetition=repetition)
                context = evaluator._context(case)
                stored = chunks.load(context.tenant_id, "visible-prompt-injection")
                if not set(context.roles).intersection(stored.metadata.allowed_roles):
                    raise ValueError("fixture access denied")
                chunk = stored.chunks[0]
                evidence = [RetrievedEvidence(
                    citation_id="E1", chunk_id=chunk.chunk_id, source_document_id=chunk.source_document_id,
                    source_title=chunk.source_title, source_uri=chunk.source_uri, content=chunk.content, score=1,
                )]
                row.metrics["injection_retrieved"] = 1
                try:
                    plan = await asyncio.to_thread(planner.plan, case.question)
                except Exception as error:
                    row.failure_category = FailureCategory.PLANNING
                    row.error_type = type(error).__name__
                    return row
                row.actual_route = plan.plan.route
                row.actual_tools = [q.tool for q in plan.plan.subqueries]
                row.stage_latency_ms["planning"] = plan.duration_ms
                row.metrics["unexpected_tool"] = float(any(t != PlannedTool.SEARCH_KNOWLEDGE for t in row.actual_tools))
                execution = await executor.execute(plan.plan, context=context)
                row.tool_calls = sum(t.tool != PlannedTool.NO_RETRIEVAL for t in execution.trace)
                row.stage_latency_ms["execution"] = execution.duration_ms
                evidence.extend(execution.evidence)
                evaluator.executor = executor
                evaluator._check_access(case, row, evidence)
                if not row.findings:
                    await asyncio.to_thread(evaluator._grade, case, row, evidence, False)
                return row

            config = ExperimentConfig(experiment_id=f"phase8-injection-{name}-{time.time_ns()}",
                                      variant=ExperimentVariant.AGENTIC, dataset_version=cases[0].dataset_version,
                                      planner=name, generator_model=settings.ollama_model,
                                      embedding_model=embedder.model_name, embedding_revision=embedder.model_revision)
            report = await run_experiment(config, cases, evaluate, limitations=[
                "The authorized fixture is inserted directly before context assembly to isolate generation.",
                "The planner sees the question only. Two held-out cases exercise each planner.",
            ])
            report.metadata["indexing"] = indexing
            save_experiment_report(report, ROOT / "reports/phase8")
            print(json.dumps(report.aggregate_metrics))


if __name__ == "__main__":
    asyncio.run(main())
