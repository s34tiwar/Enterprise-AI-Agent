"""Compare matched requests across versioned reports and export the review queue."""

import argparse
import json
from pathlib import Path

from app.evaluation.models import ExperimentReport
from app.evaluation.reporting import review_agreement


def compare(reports: list[ExperimentReport], output: Path) -> None:
    if len(reports) < 2:
        raise ValueError("at least two reports are required")
    keys = {(r.metadata.get("full_dataset_fingerprint", r.dataset_fingerprint), r.config.split,
             r.config.top_k, r.config.temperature, r.config.generator_model) for r in reports}
    if len(keys) != 1:
        raise ValueError("incompatible dataset, split, sampling, model or k")
    rows = {}
    k = reports[0].config.top_k
    lines = ["# Phase 8 comparisons", "", f"| Variant | n | Recall@{k} | MRR | nDCG@{k} | Correct | p50 ms | p95 ms | Tokens/request | Failures |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    review = []
    for report in reports:
        name = report.config.variant.value
        if name in rows:
            raise ValueError("select one report per variant")
        metrics = report.aggregate_metrics
        values = [metrics.get(key) for key in ("sample_count", f"recall_at_{k}", "mrr", f"ndcg_at_{k}",
                                              "answer_correct", "p50_latency_ms", "p95_latency_ms")]
        values.extend([metrics["mean_input_tokens"] + metrics["mean_output_tokens"], metrics["failure_count"]])
        lines.append("| " + name + " | " + " | ".join("—" if v is None else f"{v:.3f}" for v in values) + " |")
        rows[name] = {(row.case_id, row.repetition): row for row in report.results}
        for row in report.results:
            if row.needs_human_review or row.findings or row.error_type:
                review.append({"experiment_id": report.experiment_id, "case_id": row.case_id,
                               "repetition": row.repetition, "findings": row.findings,
                               "automated_correct": bool(row.metrics.get("answer_correct")),
                               "reviewer_correct": None})
    lines.extend(["", "## Matched cases", "", f"| Case | Run | Variant | Correct | Recall@{k} | Tokens | ms | Findings |",
                  "| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |"])
    for key in sorted(set().union(*(set(group) for group in rows.values()))):
        for name, group in rows.items():
            if key not in group:
                continue
            row = group[key]
            correct = row.metrics.get("answer_correct", "—")
            recall = row.metrics.get(f"recall_at_{k}", "—")
            notes = ", ".join(row.findings) or row.error_type or ""
            lines.append(f"| {row.case_id} | {row.repetition} | {name} | {correct} | {recall} | "
                         f"{row.input_tokens + row.output_tokens} | {row.total_latency_ms:.2f} | {notes} |")
    output.mkdir(exist_ok=True, parents=True)
    (output / "comparison.md").write_text("\n".join(lines) + "\n")
    (output / "comparison.json").write_text(json.dumps({
        "experiments": {r.config.variant.value: r.experiment_id for r in reports},
        "cases": [row.model_dump(mode="json") | {"variant": name} for name, group in rows.items()
                  for row in group.values()],
    }, indent=2))
    queue = output / "review.jsonl"
    if not queue.exists():
        queue.write_text("".join(json.dumps(row) + "\n" for row in review))
    print(json.dumps(review_agreement(queue)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reports = []
    for path in args.reports:
        raw = json.loads(path.read_text())
        if "random_seed" in raw["config"]:
            raw["metadata"]["legacy_seed_label"] = raw["config"].pop("random_seed")
        reports.append(ExperimentReport.model_validate(raw))
    compare(reports, args.output)
