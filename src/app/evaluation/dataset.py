"""Loading, validation, and reproducible fingerprinting for Phase 8 datasets."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.models import DatasetSplit, EvalCase


class DatasetSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_version: str
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    case_count: int
    split_counts: dict[str, int]
    category_counts: dict[str, int]


def dataset_fingerprint(cases: list[EvalCase]) -> str:
    canonical = json.dumps(
        [case.model_dump(mode="json") for case in sorted(cases, key=lambda item: item.case_id)],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def load_eval_cases(path: Path, *, split: DatasetSplit | None = None) -> list[EvalCase]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("evaluation dataset must be a JSON array")
    cases = [EvalCase.model_validate(item) for item in raw]
    ids = [case.case_id for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("evaluation case IDs must be unique")
    questions = {" ".join(case.question.casefold().split()) for case in cases}
    if len(questions) != len(cases):
        raise ValueError("duplicate question across evaluation cases")
    versions = {case.dataset_version for case in cases}
    if len(versions) != 1:
        raise ValueError("all cases must use one dataset version")
    if not {case.split for case in cases}.issuperset({DatasetSplit.DEVELOPMENT, DatasetSplit.TEST}):
        raise ValueError("dataset must contain development and held-out test cases")
    selected = [case for case in cases if split is None or case.split is split]
    if not selected:
        raise ValueError("selected split is empty")
    return selected


def validate_source_labels(cases: list[EvalCase], root: Path) -> None:
    """Compare labels to source fixtures independently of the retrieval implementation."""
    sources = {}
    for folder, name, key in (
        ("documents", "documents", "document_id"),
        ("documents", "phase5_conflicting", "document_id"),
        ("crm", "claims", "claim_id"),
        ("crm", "cases", "case_id"),
        ("crm", "customers", "customer_id"),
    ):
        for raw in json.loads((root / "data" / folder / f"{name}.json").read_text()):
            sources[raw[key]] = raw
    from app.services.authorization import AuthorizationPolicy, TOOL_PERMISSIONS
    for case in cases:
        role = case.identity.roles[0]
        permissions = AuthorizationPolicy.permissions_for_role(role)
        for source_id in case.relevant_document_ids + case.relevant_record_ids:
            source = sources.get(source_id)
            if not source:
                raise ValueError(f"{case.case_id} has an unknown source")
            tool = {"CLM": "get_claim", "CUST": "get_customer", "CASE": "get_case",
                    "DOC": "search_knowledge"}[source_id.split("-")[0]]
            allowed = (source["tenant_id"] == case.identity.tenant_id and role in source["authorized_roles"]
                       and TOOL_PERMISSIONS[tool] in permissions)
            if allowed != case.expected_authorized or tool not in case.expected_tools:
                raise ValueError(f"{case.case_id} has inconsistent source or access labels")


def summarize_dataset(cases: list[EvalCase]) -> DatasetSummary:
    if not cases:
        raise ValueError("cannot summarize an empty dataset")
    return DatasetSummary(
        dataset_version=cases[0].dataset_version,
        fingerprint=dataset_fingerprint(cases),
        case_count=len(cases),
        split_counts=dict(Counter(case.split.value for case in cases)),
        category_counts=dict(Counter(case.category.value for case in cases)),
    )
