"""Deadline-bounded concurrent execution of trusted query plans."""

import asyncio
import json
import time
from app.core.performance import timed

from app.core.config import Settings, get_settings
from app.models.agentic import (
    AgentTraceEvent,
    ExecutionOutcome,
    PlannedTool,
    QueryPlan,
    RankedDocumentCandidate,
    Subquery,
    TraceStatus,
)
from app.models.rag import EvidenceSourceType, RetrievedEvidence
from app.models.retrieval import VerifiedRetrievalContext
from app.services.crm_agent import CRMToolExecutor
from app.services.hybrid_search import AuthorizedHybridSearch
from app.services.reranker import CrossEncoderReranker
from app.models.security import AuditDecision
from app.services.security_audit import SecurityAuditLogger, get_security_audit_logger


class AgentExecutionError(Exception):
    pass


class AgenticPlanExecutor:
    def __init__(
        self,
        *,
        crm: CRMToolExecutor,
        hybrid: AuthorizedHybridSearch,
        reranker: CrossEncoderReranker | None = None,
        audit: SecurityAuditLogger | None = None,
        settings: Settings | None = None,
        parallel: bool = True,
    ) -> None:
        self.crm = crm
        self.hybrid = hybrid
        self.reranker = reranker
        self.audit = audit or get_security_audit_logger()
        self.settings = settings or get_settings()
        self.parallel = parallel

    async def execute(
        self,
        plan: QueryPlan,
        *,
        context: VerifiedRetrievalContext,
    ) -> ExecutionOutcome:
        started_at = time.perf_counter()
        if len(plan.subqueries) > self.settings.agent_max_tool_calls:
            raise AgentExecutionError("plan exceeds tool-call limit")
        with timed("execution"):
            return await self._run(plan, context, started_at)

    async def _run(self, plan, context, started_at):
        pending = {item.subquery_id: item for item in plan.subqueries}
        completed: set[str] = set()
        failed: set[str] = set()
        evidence: list[RetrievedEvidence] = []
        trace: list[AgentTraceEvent] = []
        try:
            async with asyncio.timeout(self.settings.agent_total_deadline_seconds):
                while pending:
                    skipped = [
                        item for item in pending.values() if set(item.depends_on) & failed
                    ]
                    for item in skipped:
                        trace.append(
                            AgentTraceEvent(
                                subquery_id=item.subquery_id,
                                tool=item.tool,
                                status=TraceStatus.SKIPPED,
                                duration_ms=0,
                                evidence_count=0,
                                error_type="dependency_failed",
                            )
                        )
                        self._audit(item, context, AuditDecision.DENY, "dependency_failed", 0, 0)
                        failed.add(item.subquery_id)
                        del pending[item.subquery_id]
                    ready = [
                        item
                        for item in pending.values()
                        if set(item.depends_on).issubset(completed)
                    ]
                    if not ready and pending:
                        raise AgentExecutionError("plan dependency graph cannot progress")
                    if not self.parallel:
                        ready = ready[:1]
                    results = await asyncio.gather(
                        *(self._execute_one(item, context) for item in ready),
                        return_exceptions=True,
                    )
                    for item, result in zip(ready, results, strict=True):
                        del pending[item.subquery_id]
                        if isinstance(result, BaseException):
                            failed.add(item.subquery_id)
                            trace.append(
                                AgentTraceEvent(
                                    subquery_id=item.subquery_id,
                                    tool=item.tool,
                                    status=TraceStatus.FAILED,
                                    duration_ms=0,
                                    evidence_count=0,
                                    error_type=type(result).__name__,
                                )
                            )
                            self._audit(item, context, AuditDecision.ERROR, type(result).__name__, 0, 0)
                        else:
                            item_evidence, duration_ms = result
                            evidence.extend(item_evidence)
                            completed.add(item.subquery_id)
                            trace.append(
                                AgentTraceEvent(
                                    subquery_id=item.subquery_id,
                                    tool=item.tool,
                                    status=TraceStatus.SUCCEEDED,
                                    duration_ms=duration_ms,
                                    evidence_count=len(item_evidence),
                                )
                            )
                            self._audit(item, context, AuditDecision.ALLOW, "completed", duration_ms, len(item_evidence))
        except asyncio.CancelledError:
            for item in pending.values():
                self._audit(item, context, AuditDecision.ERROR, "cancelled", 0, 0)
            raise
        except TimeoutError:
            for item in pending.values():
                trace.append(
                    AgentTraceEvent(
                        subquery_id=item.subquery_id,
                        tool=item.tool,
                        status=TraceStatus.FAILED,
                        duration_ms=0,
                        evidence_count=0,
                        error_type="deadline_exceeded",
                    )
                )
                self._audit(item, context, AuditDecision.ERROR, "deadline_exceeded", 0, 0)
            failed.update(pending)
        return ExecutionOutcome(
            evidence=evidence,
            trace=trace,
            partial_failure=bool(failed),
            duration_ms=(time.perf_counter() - started_at) * 1000,
        )

    async def _execute_one(
        self,
        subquery: Subquery,
        context: VerifiedRetrievalContext,
    ) -> tuple[list[RetrievedEvidence], float]:
        started_at = time.perf_counter()
        if subquery.tool is PlannedTool.NO_RETRIEVAL:
            return [], 0
        if subquery.tool is PlannedTool.SEARCH_KNOWLEDGE:
            if self.settings.agent_retrieval_mode == "semantic":
                semantic = await asyncio.to_thread(
                    self.hybrid.semantic.retrieve,
                    subquery.query,
                    context=context,
                    top_k=self.settings.hybrid_candidate_depth,
                )
                candidates = [
                    RankedDocumentCandidate(
                        result=result,
                        semantic_rank=index,
                        semantic_score=result.score,
                        rrf_score=0,
                    )
                    for index, result in enumerate(semantic.results, start=1)
                ]
            else:
                hybrid = await asyncio.to_thread(
                    self.hybrid.search,
                    subquery.query,
                    context=context,
                )
                candidates = hybrid.candidates
            if (
                self.settings.agent_retrieval_mode == "hybrid_rerank"
                and self.reranker is not None
                and self.settings.reranker_enabled
            ):
                reranked = await asyncio.to_thread(
                    self.reranker.rerank,
                    subquery.query,
                    candidates,
                    top_k=self.settings.rag_default_top_k,
                )
                candidates = reranked.candidates
            else:
                candidates = candidates[: self.settings.rag_default_top_k]
            evidence = [
                RetrievedEvidence(
                    citation_id=f"E{index}",
                    source_type=EvidenceSourceType.DOCUMENT,
                    chunk_id=item.result.chunk_id,
                    source_document_id=item.result.source_document_id,
                    source_title=item.result.source_title,
                    source_uri=item.result.source_uri,
                    content=item.result.content,
                    score=item.result.score,
                    page_number=item.result.page_number,
                    section_path=item.result.section_path,
                    source_reference=item.result.source_reference,
                )
                for index, item in enumerate(candidates, start=1)
            ]
            return evidence, (time.perf_counter() - started_at) * 1000

        role = context.roles[0]
        arguments = self._trusted_arguments(subquery)
        result = await asyncio.to_thread(
            self.crm.execute,
            tool_name=subquery.tool.value,
            arguments=arguments,
            tenant_id=context.tenant_id,
            role=role,
            identity_reference=context.identity_reference,
            request_id=context.request_id,
        )
        payload = json.loads(result.content)
        if "error" in payload or not result.evidence_ids:
            return [], (time.perf_counter() - started_at) * 1000
        record_id = result.evidence_ids[0]
        evidence = RetrievedEvidence(
            citation_id="E1",
            source_type=EvidenceSourceType.CRM,
            chunk_id=f"crm:{subquery.tool.value}:{record_id}",
            record_id=record_id,
            source_title=f"CRM {subquery.tool.value}",
            source_uri=f"crm://{subquery.tool.value}/{record_id}",
            content=json.dumps(payload, sort_keys=True),
            score=1,
            source_reference=record_id,
        )
        return [evidence], (time.perf_counter() - started_at) * 1000

    @staticmethod
    def _trusted_arguments(subquery: Subquery) -> dict[str, str]:
        expected = {
            PlannedTool.GET_CLAIM: "claim_id",
            PlannedTool.GET_CUSTOMER: "customer_id",
            PlannedTool.GET_CASE: "case_id",
        }[subquery.tool]
        value = subquery.arguments.get(expected)
        return {expected: value} if value is not None else {}

    def _audit(
        self,
        subquery: Subquery,
        context: VerifiedRetrievalContext,
        decision: AuditDecision,
        reason: str,
        duration_ms: float,
        evidence_count: int,
    ) -> None:
        self.audit.record(
            request_id=context.request_id,
            identity_reference=context.identity_reference,
            action=f"agent_tool.{subquery.tool.value}",
            resource_scope=context.tenant_id,
            decision=decision,
            reason=reason,
            duration_ms=duration_ms,
            metadata={"evidence_count": evidence_count},
        )
