from pathlib import Path

from app.evaluation.rag import RAGEvaluationReport, evaluate_rag_answer, load_rag_cases
from app.models.rag import RAGAnswer, RAGMetrics


DATASET = Path("data/evaluation/phase5_rag.json")


def answer(
    text: str,
    *,
    document_id: str | None = None,
    abstain: bool = False,
) -> RAGAnswer:
    citations = []
    if document_id:
        citations = [
            {
                "citation_id": "E1",
                "chunk_id": "chunk-1",
                "source_document_id": document_id,
                "source_title": "Document",
                "source_uri": "kb://document",
            }
        ]
    return RAGAnswer(
        answer=text,
        citations=citations,
        insufficient_evidence=abstain,
        metrics=RAGMetrics(
            retrieval_ms=1,
            context_building_ms=1,
            generation_ms=1,
            end_to_end_ms=3,
            retrieved_evidence_count=len(citations),
            included_evidence_count=len(citations),
            evidence_token_count=10,
            context_truncated=False,
            top_k=3,
        ),
    )


def test_phase5_dataset_covers_required_categories() -> None:
    cases = load_rag_cases(DATASET)

    assert len(cases) == 10
    assert {case.category.value for case in cases} == {
        "answerable",
        "unanswerable",
        "conflicting",
        "permission_restricted",
    }


def test_evaluator_scores_correctness_citations_support_and_abstention() -> None:
    cases = load_rag_cases(DATASET)
    answerable = cases[0]
    unanswerable = next(case for case in cases if case.category.value == "unanswerable")

    grounded = evaluate_rag_answer(
        answerable,
        answer(
            "Send a reminder within three business days.",
            document_id="DOC-1001",
        ),
    )
    abstained = evaluate_rag_answer(
        unanswerable,
        answer("Insufficient evidence.", abstain=True),
    )
    report = RAGEvaluationReport(system="test-rag", cases=[grounded, abstained])

    assert grounded.answer_correct is True
    assert grounded.citations_valid is True
    assert grounded.facts_supported is True
    assert abstained.abstention_correct is True
    assert report.answer_correctness == 1
    assert report.citation_validity == 1
    assert report.abstention_accuracy == 1
    assert report.unsupported_answer_rate == 0
