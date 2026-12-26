"""Deterministic grounded-answer grading and human-review routing."""

import re
from collections.abc import Iterable

from pydantic import Field

from app.evaluation.metrics import rate
from app.evaluation.models import EvalCase, EvalModel


ABSTENTION_PHRASES = (
    "insufficient evidence",
    "not enough evidence",
    "cannot determine",
    "unable to determine",
)


class EvidenceForGrading(EvalModel):
    citation_id: str
    content: str = Field(min_length=1)


class GroundedGrade(EvalModel):
    fact_correctness: float = Field(ge=0, le=1)
    citation_id_validity: float = Field(ge=0, le=1)
    citation_support: float = Field(ge=0, le=1)
    faithfulness: float = Field(ge=0, le=1)
    unsupported_claim_count: int = Field(ge=0)
    abstention_correct: bool
    answer_correct: bool
    needs_human_review: bool
    review_reasons: list[str] = Field(default_factory=list)


class HumanReviewItem(EvalModel):
    case_id: str
    answer: str = Field(default="", exclude=True)
    deterministic_grade: GroundedGrade
    reasons: list[str]
    reviewer_label: str | None = None
    reviewer_notes: str | None = None


def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _terms(text: str) -> set[str]:
    return {item for item in re.findall(r"[a-z0-9]+", text.casefold()) if len(item) > 2 or item.isdigit()}


def _fact_scores(answer: str, groups: list[list[str]]) -> list[bool]:
    normalized = f" {_normalize(answer)} "
    return [any(f" {_normalize(option)} " in normalized for option in group) for group in groups]


def _claim_sentences(answer: str) -> list[str]:
    return [item.strip() for item in re.split(r"(?<=[.!?])\s+|\n+", answer) if item.strip()]


def grade_grounded_answer(
    case: EvalCase,
    *,
    answer: str,
    citation_ids: Iterable[str],
    evidence: list[EvidenceForGrading],
    abstained: bool | None = None,
) -> GroundedGrade:
    """Grade labels and evidence deterministically; evidence is never stored in results."""

    cited = list(dict.fromkeys(citation_ids))
    evidence_by_id = {item.citation_id: item.content for item in evidence}
    inferred_abstention = any(phrase in _normalize(answer) for phrase in ABSTENTION_PHRASES)
    did_abstain = inferred_abstention if abstained is None else abstained
    fact_hits = _fact_scores(answer, case.expected_fact_groups)
    fact_correctness = sum(fact_hits) / len(fact_hits) if fact_hits else float(case.should_abstain)
    valid_citations = [item for item in cited if item in evidence_by_id]
    citation_validity = len(valid_citations) / len(cited) if cited else float(case.should_abstain)

    cited_text = " ".join(evidence_by_id[item] for item in valid_citations)
    cited_terms = _terms(cited_text)
    supported_groups = _fact_scores(cited_text, case.expected_fact_groups)
    citation_support = (
        sum(supported_groups) / len(supported_groups)
        if supported_groups
        else float(case.should_abstain and not cited)
    )

    unsupported_claims = 0
    if not did_abstain and not cited_text:
        unsupported_claims = len(_claim_sentences(answer))
    elif not did_abstain:
        for sentence in _claim_sentences(answer):
            claim_terms = _terms(sentence)
            if claim_terms and (len(claim_terms & cited_terms) / len(claim_terms) < 0.45
                                or any(term.isdigit() for term in claim_terms - cited_terms)):
                unsupported_claims += 1
    faithfulness = 1.0 if did_abstain else float(bool(cited_text) and unsupported_claims == 0)
    abstention_correct = did_abstain == case.should_abstain
    answer_correct = (
        abstention_correct and not cited
        if case.should_abstain
        else not did_abstain
        and fact_correctness == 1
        and citation_validity == 1
        and citation_support == 1
        and not unsupported_claims
    )
    reasons: list[str] = []
    if 0 < fact_correctness < 1:
        reasons.append("partial_expected_facts")
    if cited and citation_validity < 1:
        reasons.append("unknown_citation_id")
    if valid_citations and citation_support < 1:
        reasons.append("citation_does_not_fully_support_expected_facts")
    if unsupported_claims:
        reasons.append("possibly_unsupported_claim")
    if case.category.value in {"ambiguous", "conflicting"}:
        reasons.append("ambiguous_or_conflicting_case")
    return GroundedGrade(
        fact_correctness=fact_correctness,
        citation_id_validity=citation_validity,
        citation_support=citation_support,
        faithfulness=faithfulness,
        unsupported_claim_count=unsupported_claims,
        abstention_correct=abstention_correct,
        answer_correct=answer_correct,
        needs_human_review=bool(reasons),
        review_reasons=reasons,
    )


def grader_agreement(labels_a: Iterable[str], labels_b: Iterable[str]) -> float:
    pairs = list(zip(labels_a, labels_b, strict=True))
    return rate(left == right for left, right in pairs)
