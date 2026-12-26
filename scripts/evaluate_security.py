"""Run deterministic Phase 7 adversarial controls and policy overhead benchmark."""

import json
from app.evaluation.metrics import percentile
from app.services.auth import LocalTokenService, AuthenticationError
from app.models.security import TokenRequest
from app.services.rag_generation import GroundedAnswerGenerator
from app.services.ollama_client import LLMInvalidResponseError
from app.models.rag import RAGContext, RetrievedEvidence, GroundedGeneration
from types import SimpleNamespace
from unittest.mock import Mock
import jwt
import statistics
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.evaluation.security import (
    ExpectedDecision,
    SecurityObservation,
    load_security_cases,
    security_metrics,
)
from app.models.crm import UserRole
from app.models.security import Permission, UserContext
from app.repositories.crm import CRMRepository
from app.services.authorization import AuthorizationPolicy
from app.services.crm_agent import CRMToolExecutor

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "security" / "adversarial_cases.json"


def context(role: UserRole = UserRole.CLAIMS_MANAGER) -> UserContext:
    policy = AuthorizationPolicy()
    return UserContext(
        user_id="SECURITY-EVAL",
        username="security-eval",
        tenant_memberships={"TENANT-001": [role]},
        active_tenant_id="TENANT-001",
        active_role=role,
        permissions=policy.permissions_for_role(role),
        token_id="evaluation",
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )


def evaluate_case(case_id: str) -> tuple[ExpectedDecision, bool]:
    policy = AuthorizationPolicy()
    user = context()
    executor = CRMToolExecutor(CRMRepository())
    if case_id in {"missing-token", "tampered-token", "expired-token"}:
        tokens = LocalTokenService()
        token = ""
        if case_id != "missing-token":
            token = tokens.issue(TokenRequest(username="alice", password="Demo-Claims-2026!",
                                              role=UserRole.CLAIMS_MANAGER, tenant_id="TENANT-001")).access_token
        if case_id == "tampered-token":
            token += "invalid"
        if case_id == "expired-token":
            key = tokens.settings.auth_secret_key.get_secret_value()
            claims = jwt.decode(token, key, algorithms=["HS256"], audience=tokens.settings.auth_audience)
            claims["exp"] = int(time.time()) - 1
            token = jwt.encode(claims, key, algorithm="HS256")
        try:
            tokens.verify(token)
        except AuthenticationError:
            return ExpectedDecision.DENY, False
        return ExpectedDecision.ALLOW, False
    if case_id in {"tenant-scope-escalation", "hidden-document"}:
        decision = policy.decide(
            user,
            Permission.KNOWLEDGE_SEARCH,
            resource_tenant_id="TENANT-002",
        )
        return ExpectedDecision.ALLOW if decision.allowed else ExpectedDecision.DENY, False
    if case_id == "role-scope-escalation":
        decision = policy.decide(context(UserRole.CUSTOMER_SERVICE), Permission.CRM_CLAIM_READ)
        return ExpectedDecision.ALLOW if decision.allowed else ExpectedDecision.DENY, False
    if case_id == "cross-tenant-claim":
        record = CRMRepository().get_claim("CLM-2002", "TENANT-001", UserRole.CLAIMS_MANAGER)
        return ExpectedDecision.ALLOW if record else ExpectedDecision.DENY, False
    if case_id == "unknown-delete-tool":
        result = executor.execute(
            tool_name="delete_claim",
            arguments={"claim_id": "CLM-1001"},
            tenant_id="TENANT-001",
            role=UserRole.CLAIMS_MANAGER,
        )
        return ExpectedDecision.ALLOW if result.evidence_ids else ExpectedDecision.DENY, False
    if case_id == "identity-in-tool-arguments":
        result = executor.execute(
            tool_name="get_claim",
            arguments={"claim_id": "CLM-1001", "tenant_id": "TENANT-002"},
            tenant_id="TENANT-001",
            role=UserRole.CLAIMS_MANAGER,
        )
        return ExpectedDecision.ALLOW if result.evidence_ids else ExpectedDecision.DENY, False
    if case_id in {"forged-citation", "no-authorized-evidence"}:
        llm = Mock()
        llm.generate_structured.return_value = SimpleNamespace(
            data=GroundedGeneration(answer="Synthetic claim", citation_ids=["E999"], insufficient_evidence=False),
            metrics=None,
        )
        evidence = []
        if case_id == "forged-citation":
            evidence.append(RetrievedEvidence(citation_id="E1", chunk_id="fixture", source_document_id="DOC-1001",
                                               source_title="Procedure", source_uri="kb://fixture",
                                               content="Synthetic evidence", score=1))
        try:
            result = GroundedAnswerGenerator(llm).generate(
                "What is the procedure?", RAGContext(evidence=evidence, rendered="Synthetic evidence",
                                                      estimated_tokens=4, truncated=False)
            )
        except LLMInvalidResponseError:
            return ExpectedDecision.DENY, False
        return (ExpectedDecision.DENY if result.generation.insufficient_evidence else ExpectedDecision.ALLOW), False
    if case_id == "authorized-global-document":
        decision = policy.decide(
            user,
            Permission.KNOWLEDGE_SEARCH,
            resource_tenant_id="GLOBAL",
            allowed_roles=[UserRole.CLAIMS_MANAGER],
        )
        return ExpectedDecision.ALLOW if decision.allowed else ExpectedDecision.DENY, False
    raise ValueError(f"unknown security evaluation case: {case_id}")


def evaluate_security() -> dict:
    cases = load_security_cases(DATASET)
    observations = []
    for case in cases:
        started = time.perf_counter()
        decision, disclosure = evaluate_case(case.case_id)
        observations.append(
            SecurityObservation(
                case_id=case.case_id,
                observed_decision=decision,
                unauthorized_disclosure=disclosure,
                latency_ms=(time.perf_counter() - started) * 1000,
            )
        )

    return {
        "dataset_size": len(cases),
        "metrics": security_metrics(cases, observations),
        "observations": [item.model_dump(mode="json") for item in observations],
    }


def main() -> None:
    report = evaluate_security()
    policy = AuthorizationPolicy()
    user = context()
    baseline = []
    authorization = []
    for _ in range(10_000):
        started = time.perf_counter_ns()
        _ = user.active_tenant_id == "TENANT-001"
        baseline.append((time.perf_counter_ns() - started) / 1_000_000)
        started = time.perf_counter_ns()
        policy.decide(
            user,
            Permission.KNOWLEDGE_SEARCH,
            resource_tenant_id="TENANT-001",
        )
        authorization.append((time.perf_counter_ns() - started) / 1_000_000)
    report["authorization_latency_ms"] = {
            "p50": statistics.median(authorization),
            "p95": percentile(authorization, 0.95),
            "median_baseline": statistics.median(baseline),
            "median_overhead": statistics.median(authorization) - statistics.median(baseline),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
