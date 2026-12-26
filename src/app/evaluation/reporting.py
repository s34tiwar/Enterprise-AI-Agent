"""Machine-readable and human-readable Phase 8 experiment reports."""

import csv
import json
from pathlib import Path

from app.evaluation.grading import HumanReviewItem
from app.evaluation.models import ExperimentReport


def _metric(value: float) -> str:
    return f"{value:.4f}"


def render_markdown(report: ExperimentReport) -> str:
    metrics = "\n".join(
        f"| {name} | {_metric(value)} |"
        for name, value in sorted(report.aggregate_metrics.items())
    )
    failures = "\n".join(
        f"| {name} | {count} |" for name, count in sorted(report.failures_by_category.items())
    ) or "| none | 0 |"
    limitations = "\n".join(f"- {item}" for item in report.limitations) or "- None recorded."
    findings = "\n".join(
        f"| {row.case_id} | {row.repetition} | {', '.join(row.findings) or row.failure_category.value} |"
        for row in report.results if row.findings or row.error_type
    ) or "| None | | |"
    return f"""# Experiment {report.experiment_id}

Generated: {report.created_at.isoformat()}

Dataset fingerprint: `{report.dataset_fingerprint}`<br>
Variant: `{report.config.variant.value}`<br>
Split: `{report.config.split.value}`<br>
Cases: {report.dataset_case_count}<br>
Concurrency: {report.config.concurrency}

## Aggregate metrics

| Metric | Value |
| --- | ---: |
{metrics}

## Classified failures

| Category | Count |
| --- | ---: |
{failures}

## Cases for review

| Case | Run | Findings |
| --- | ---: | --- |
{findings}

## Reproduction metadata

- Platform: {report.resource_profile.platform}
- Machine: {report.resource_profile.machine}
- Python: {report.resource_profile.python_version}
- Warm-up runs: {report.resource_profile.warmup_runs}
- Cache state: {report.resource_profile.cache_state}
- Top-k: {report.config.top_k}
- Candidate depth: {report.config.candidate_depth}

## Limitations

{limitations}
"""


def save_experiment_report(report: ExperimentReport, output_directory: Path) -> dict[str, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    stem = report.experiment_id
    json_path = output_directory / f"{stem}.json"
    csv_path = output_directory / f"{stem}.csv"
    markdown_path = output_directory / f"{stem}.md"
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        fields = [
            "case_id", "repetition", "failure_category", "error_type",
            "total_latency_ms", "input_tokens", "output_tokens", "tool_calls",
            "metrics",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for result in report.results:
            writer.writerow({
                "case_id": result.case_id,
                "repetition": result.repetition,
                "failure_category": result.failure_category.value,
                "error_type": result.error_type or "",
                "total_latency_ms": result.total_latency_ms,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "tool_calls": result.tool_calls,
                "metrics": json.dumps(result.metrics, sort_keys=True),
            })
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    paths = {"json": json_path, "csv": csv_path, "markdown": markdown_path}
    queue = [
        {"case_id": row.case_id, "repetition": row.repetition, "findings": row.findings,
         "automated_correct": bool(row.metrics.get("answer_correct")), "reviewer_correct": None}
        for row in report.results if row.needs_human_review
    ]
    if queue:
        paths["review"] = output_directory / f"{stem}.review.jsonl"
        paths["review"].write_text("".join(json.dumps(row) + "\n" for row in queue))
    return paths


def review_agreement(path: Path) -> dict:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    reviewed = [row for row in rows if isinstance(row["reviewer_correct"], bool)]
    disagreements = [row["case_id"] for row in reviewed if row["automated_correct"] != row["reviewer_correct"]]
    return {"reviewed": len(reviewed), "pending": len(rows) - len(reviewed),
            "disagreements": disagreements,
            "agreement": 1 - len(disagreements) / len(reviewed) if reviewed else None}


def save_human_review_queue(items: list[HumanReviewItem], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(item.model_dump_json() + "\n" for item in items),
        encoding="utf-8",
    )
