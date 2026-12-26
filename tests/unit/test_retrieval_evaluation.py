from pathlib import Path

from app.evaluation.retrieval import (
    RetrievalEvaluationReport,
    load_retrieval_cases,
    score_retrieval_case,
)
from app.models.retrieval import SemanticSearchResult

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET = PROJECT_ROOT / "data" / "evaluation" / "phase4_retrieval.json"


def result(chunk_id: str, document_id: str) -> SemanticSearchResult:
    return SemanticSearchResult(
        score=0.9,
        chunk_id=chunk_id,
        source_document_id=document_id,
        source_title=document_id,
        source_uri=f"kb://test/{document_id}",
        content="Synthetic result",
        tenant_id="TENANT-001",
        version="1.0",
        chunk_index=0,
    )


def test_retrieval_dataset_is_valid_and_tenant_scoped() -> None:
    cases = load_retrieval_cases(DATASET)

    assert len(cases) == 6
    assert {case.tenant_id for case in cases} == {"TENANT-001", "TENANT-002"}
    assert all(case.relevant_document_ids for case in cases)


def test_precision_recall_latency_and_failure_analysis() -> None:
    case = load_retrieval_cases(DATASET)[0]
    perfect = score_retrieval_case(
        case,
        [result("a", case.relevant_document_ids[0]), result("b", "WRONG")],
        top_k=2,
        latency_ms=10,
    )
    missed = score_retrieval_case(
        case,
        [result("c", "WRONG")],
        top_k=2,
        latency_ms=30,
    )
    report = RetrievalEvaluationReport(
        backend="test",
        top_k=2,
        results=[perfect, missed],
    )

    assert perfect.precision_at_k == 0.5
    assert perfect.recall_at_k == 1
    assert missed.precision_at_k == 0
    assert missed.recall_at_k == 0
    assert report.mean_precision_at_k == 0.25
    assert report.mean_recall_at_k == 0.5
    assert report.p50_latency_ms == 20
    assert report.p95_latency_ms == 30
    assert report.failed_case_ids == [case.case_id]
