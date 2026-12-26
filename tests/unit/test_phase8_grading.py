from pathlib import Path

from app.evaluation.dataset import load_eval_cases
from app.evaluation.grading import EvidenceForGrading, grade_grounded_answer, grader_agreement


CASES = load_eval_cases(Path("data/evaluation/phase8/cases.json"))


def case(case_id: str):
    return next(item for item in CASES if item.case_id == case_id)


def test_citation_provenance_and_factual_support_are_distinct() -> None:
    evaluation_case = case("p8-document-only-01")
    evidence = [EvidenceForGrading(citation_id="E1", content="A reminder is due within three business days.")]

    supported = grade_grounded_answer(
        evaluation_case,
        answer="The reminder is due within three business days.",
        citation_ids=["E1"],
        evidence=evidence,
    )
    unsupported = grade_grounded_answer(
        evaluation_case,
        answer="The reminder is due within three business days.",
        citation_ids=["E2"],
        evidence=evidence,
    )

    assert supported.citation_id_validity == 1
    assert supported.citation_support == 1
    assert supported.answer_correct
    assert unsupported.citation_id_validity == 0
    assert not unsupported.answer_correct


def test_abstention_and_human_review_routing() -> None:
    evaluation_case = case("p8-conflicting-01")
    grade = grade_grounded_answer(
        evaluation_case,
        answer="There is insufficient evidence to resolve the conflicting deadlines.",
        citation_ids=[],
        evidence=[],
    )

    assert grade.abstention_correct
    assert grade.answer_correct
    assert grade.needs_human_review
    assert grader_agreement(["pass", "fail"], ["pass", "pass"]) == 0.5
