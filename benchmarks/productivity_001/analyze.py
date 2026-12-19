"""Summarize TB-PROD-001 JSONL run records (descriptive statistics only)."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ARMS = ("control", "treatment")
REQUIRED = {
    "benchmark_id", "benchmark_version", "arm", "repetition", "run_id",
    "run_status", "human_minutes", "accepted_deliverables", "compute_cost",
    "rework_cost", "currency", "critical_false_acceptance",
}


def load_records(path: Path) -> list[dict[str, Any]]:
    records = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {line_no}: invalid JSON: {exc}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"line {line_no}: expected a JSON object")
        missing = REQUIRED - record.keys()
        if missing:
            raise ValueError(f"line {line_no}: missing {', '.join(sorted(missing))}")
        if record["benchmark_id"] != "TB-PROD-001":
            raise ValueError(f"line {line_no}: unexpected benchmark_id")
        if record["arm"] not in ARMS:
            raise ValueError(f"line {line_no}: invalid arm")
        if record["run_status"] not in {"completed", "aborted", "failed"}:
            raise ValueError(f"line {line_no}: invalid run_status")
        for field in ("human_minutes", "accepted_deliverables", "compute_cost", "rework_cost"):
            value = record[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"line {line_no}: {field} must be non-negative")
        if not isinstance(record["critical_false_acceptance"], bool):
            raise ValueError(f"line {line_no}: critical_false_acceptance must be boolean")
        records.append(record)
    if not records:
        raise ValueError("input contains no run records")
    return records


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def summarize_arm(records: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [r for r in records if r["run_status"] == "completed"]
    accepted = sum(r["accepted_deliverables"] for r in completed)
    human_hours = sum(r["human_minutes"] for r in records) / 60
    run_hpd = [
        (r["human_minutes"] / 60) / r["accepted_deliverables"]
        for r in completed if r["accepted_deliverables"] > 0
    ]
    rates = {r.get("currency_per_hour_conversion_rate") for r in records
             if r.get("currency_per_hour_conversion_rate") is not None}
    currencies = {r["currency"] for r in records}
    adjusted = []
    for r in completed:
        rate = r.get("currency_per_hour_conversion_rate")
        n = r["accepted_deliverables"]
        if rate is not None and rate > 0 and n > 0:
            equivalent_hours = (r["human_minutes"] / 60) + (
                r["compute_cost"] + r["rework_cost"]
            ) / rate
            if equivalent_hours > 0:
                adjusted.append(n / equivalent_hours)
    return {
        "run_count": len(records),
        "completed_runs": len(completed),
        "aborted_runs": sum(r["run_status"] == "aborted" for r in records),
        "failed_runs": sum(r["run_status"] == "failed" for r in records),
        "accepted_deliverables": accepted,
        "human_hours_all_runs": round(human_hours, 6),
        "human_hours_per_accepted_deliverable_aggregate":
            round(human_hours / accepted, 6) if accepted else None,
        "human_hours_per_accepted_deliverable_run_median":
            round(_median(run_hpd), 6) if run_hpd else None,
        "human_hours_per_accepted_deliverable_run_min":
            round(min(run_hpd), 6) if run_hpd else None,
        "human_hours_per_accepted_deliverable_run_max":
            round(max(run_hpd), 6) if run_hpd else None,
        "cost_adjusted_productivity_median":
            round(_median(adjusted), 6) if adjusted else None,
        "cost_adjusted_productivity_comparable":
            len(currencies) == 1 and len(rates) == 1 and bool(adjusted),
        "currencies": sorted(currencies),
        "critical_false_acceptance_count":
            sum(r["critical_false_acceptance"] for r in records),
        "candidate_count": sum(r.get("candidate_count", 0) for r in records),
        "candidate_pass_count": sum(r.get("candidate_pass_count", 0) for r in records),
        "exact_solver_calls": sum(r.get("exact_solver_calls", 0) for r in records),
        "independent_reference_calls": sum(r.get("independent_reference_calls", 0) for r in records),
        "manual_corrections": sum(r.get("manual_corrections", 0) for r in records),
        "recomputed_tasks": sum(r.get("recomputed_tasks", 0) for r in records),
        "reused_tasks": sum(r.get("reused_tasks", 0) for r in records),
        "verification_defects": sum(r.get("verification_defects", 0) for r in records),
    }


def analyze(records: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[record["arm"]].append(record)
    arms = {arm: summarize_arm(grouped[arm]) for arm in ARMS if grouped[arm]}
    control, treatment = arms.get("control"), arms.get("treatment")
    relative = None
    if control and treatment:
        c = control["human_hours_per_accepted_deliverable_aggregate"]
        t = treatment["human_hours_per_accepted_deliverable_aggregate"]
        if c is not None and t is not None and c > 0:
            relative = (c / t) - 1
    critical = sum(r["critical_false_acceptance"] for r in records)
    return {
        "benchmark_id": "TB-PROD-001",
        "record_count": len(records),
        "arms": arms,
        "relative_reduction_in_human_hours_per_accepted_deliverable":
            round(relative, 6) if relative is not None else None,
        "productivity_claim_status":
            "blocked_critical_false_acceptance" if critical else "descriptive_only",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSONL run records")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(load_records(args.input))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
