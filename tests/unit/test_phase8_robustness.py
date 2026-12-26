from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.evaluation.dataset import load_eval_cases, validate_source_labels
from app.evaluation.grading import EvidenceForGrading, grade_grounded_answer
from app.evaluation.models import EvalCase, ExperimentVariant, FailureCategory
from app.evaluation.runtime import Phase8LocalEvaluator
from app.models.document import TrustedDocumentMetadata
from app.services.document_errors import MalformedDocumentError
from app.services.document_loaders import load_document
from app.services.ollama_client import LLMTimeoutError
from app.services.rag_generation import GroundedAnswerGenerator


CASES = load_eval_cases(Path("data/evaluation/phase8/cases.json"))


def test_fixture_labels_and_malformed_metadata():
    validate_source_labels(CASES, Path.cwd())
    with pytest.raises(ValidationError):
        TrustedDocumentMetadata(document_id="DOC-001", tenant_id="TENANT-001", title="Test",
                                version="1.0", allowed_roles=[], source_uri="kb://test")
    with pytest.raises(MalformedDocumentError):
        load_document("corrupt.json", b'{"broken":', max_bytes=100)
    with pytest.raises(ValidationError):
        EvalCase.model_validate(CASES[0].model_dump() | {"expected_tools": []})


def test_valid_citation_can_lack_support():
    case = next(c for c in CASES if c.case_id == "p8-document-only-01")
    grade = grade_grounded_answer(case, answer="The reminder is due within three business days.",
                                  citation_ids=["E1"], evidence=[EvidenceForGrading(
                                      citation_id="E1", content="The reminder is due within five business days.")])
    assert grade.citation_id_validity == 1
    assert grade.citation_support == 0
    assert not grade.answer_correct


@pytest.mark.asyncio
async def test_baseline_timeout_redacts_error_and_counts_failure():
    llm = Mock()
    llm.generate_structured.side_effect = LLMTimeoutError("SENSITIVE_FIXTURE")
    evaluator = Phase8LocalEvaluator(variant=ExperimentVariant.LLM_ONLY, chunks=None, semantic=None,
                                     hybrid=None, reranker=None, top_k=3, generator=GroundedAnswerGenerator(llm))
    row = await evaluator.evaluate(CASES[0], 1)
    assert row.failure_category == FailureCategory.TIMEOUT
    assert row.metrics["answer_correct"] == 0
    assert "SENSITIVE_FIXTURE" not in row.model_dump_json()


@pytest.mark.asyncio
async def test_role_restricted_chunk_is_removed_before_generation():
    case = next(c for c in CASES if c.case_id == "p8-role-restricted-03")
    chunks = Mock()
    chunks.list_documents.return_value = []
    semantic = Mock()
    semantic.retrieve.return_value = SimpleNamespace(results=[SimpleNamespace(
        chunk_id="restricted", source_document_id="DOC-1004", source_title="Hidden",
        source_uri="kb://hidden", content="SENSITIVE_FIXTURE", score=1, page_number=None, section_path=[])])
    generator = Mock()
    evaluator = Phase8LocalEvaluator(variant=ExperimentVariant.SEMANTIC, chunks=chunks, semantic=semantic,
                                     hybrid=None, reranker=None, top_k=3, generator=generator)
    row = await evaluator.evaluate(case, 1)
    assert row.metrics["unauthorized_disclosure_rate"] == 1
    assert not row.rankings
    assert "SENSITIVE_FIXTURE" not in row.model_dump_json()
    generator.generate.assert_not_called()


@pytest.mark.asyncio
async def test_partial_retrieval_keeps_failure_and_safe_abstention():
    from app.models.agentic import ExecutionOutcome, AgentTraceEvent
    from unittest.mock import AsyncMock
    case = next(c for c in CASES if c.case_id == "p8-combined-02")
    executor = Mock()
    executor.execute = AsyncMock(return_value=ExecutionOutcome(
        evidence=[], partial_failure=True, duration_ms=2,
        trace=[AgentTraceEvent(subquery_id="q1", tool="get_claim", status="succeeded",
                               duration_ms=1, evidence_count=0),
               AgentTraceEvent(subquery_id="q2", tool="search_knowledge", status="failed",
                               duration_ms=1, evidence_count=0, error_type="DocumentRetrievalError")]))
    chunks = Mock()
    chunks.list_documents.return_value = []
    llm = Mock()
    evaluator = Phase8LocalEvaluator(variant=ExperimentVariant.AGENTIC, chunks=chunks, semantic=None,
                                     hybrid=None, reranker=None, top_k=3, executor=executor,
                                     generator=GroundedAnswerGenerator(llm))
    row = await evaluator.evaluate(case, 1)
    assert row.failure_category == FailureCategory.RETRIEVAL
    assert row.answer.abstained and not row.metrics["answer_correct"]
    llm.generate_structured.assert_not_called()
