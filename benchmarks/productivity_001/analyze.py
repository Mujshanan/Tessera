#!/usr/bin/env python3
"""Summarize TB-PROD-001 JSONL run records using only the Python standard library.

This script calculates descriptive metrics; it does not validate engineering
results or replace JSON Schema validation of input records.
"""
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
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {line_number}: invalid JSON: {exc}") from exc
        if not isinstance(item, dict):
            raise ValueError(f"line {line_number}: each JSONL record must be an object")
        missing = REQUIRED - item.keys()
        if missing:
            raise ValueError(f"line {line_number}: missing fields: {', '.join(sorted(missing))}")
        if item["benchmark_id"] != "TB-PROD-001":
            raise ValueError(f"line {line_number}: unexpected benchmark_id")
        if item["arm"] not in ARMS:
            raise ValueError(f"line {line_number}: arm must be one of {ARMS}")
        if item["run_status"] not in {"completed", "aborted", "failed"}:
            raise ValueError(f"line {line_number}: invalid run_status")
        for field in ("human_minutes", "accepted_deliverables", "compute_cost", "rework_cost"):
            value = item[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"line {line_number}: {field} must be a non-negative number")
        if not isinstance(item["critical_false_acceptance"], bool):
            raise ValueError(f"line {line_number}: critical_false_acceptance must be boolean")
        records.append(item)
    if not records:
        raise ValueError("input contains no run records")
    return records


def median_or_none(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def summarize_arm(records: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [r for r in records if r["run_status"] == "completed"]
    accepted = sum(int(r["accepted_deliverables"]) for r in completed)
    human_hours = sum(float(r["human_minutes"]) for r in records) / 60.0
    per_run_hpd: list[float] = []
    adjusted_productivity: list[float] = []
    currencies = {r["currency"] for r in records}
    rates = {
        r.get("currency_per_hour_conversion_rate")
        for r in records
        if r.get("currency_per_hour_conversion_rate") is not None
    }

    for r in completed:
        n = int(r["accepted_deliverables"])
        if n:
            per_run_hpd.append((float(r["human_minutes"]) / 60.0) / n)
            rate = r.get("currency_per_hour_conversion_rate")
            if rate is not None and rate > 0:
                equivalent_hours = (
                    float(r["human_minutes"]) / 60.0
                    + (float(r["compute_cost"]) + float(r["rework_cost"])) / float(rate)
                )
                if equivalent_hours > 0:
                    adjusted_productivity.append(n / equivalent_hours)

    all_costs_same_currency = len(currencies) == 1
    consistent_rate = len(rates) <= 1
    return {
        "run_count": len(records),
        "completed_runs": len(completed),
        "aborted_runs": sum(r["run_status"] == "aborted" for r in records),
        "failed_runs": sum(r["run_status"] == "failed" for r in records),
        "accepted_deliverables": accepted,
        "human_hours_all_runs": round(human_hours, 6),
        "human_hours_per_accepted_deliverable_aggregate": (
            round(human_hours / accepted, 6) if accepted else None
        ),
        "human_hours_per_accepted_deliverable_run_median": (
            round(median_or_none(per_run_hpd), 6) if per_run_hpd else None
        ),
        "human_hours_per_accepted_deliverable_run_min": (
            round(min(per_run_hpd), 6) if per_run_hpd else None
        ),
        "human_hours_per_accepted_deliverable_run_max": (
            round(max(per_run_hpd), 6) if per_run_hpd else None
        ),
        "cost_adjusted_productivity_median": (
            round(median_or_none(adjusted_productivity), 6)
            if adjusted_productivity else None
        ),
        "cost_adjusted_productivity_comparable": (
            all_costs_same_currency and consistent_rate and bool(adjusted_productivity)
        ),
        "currencies": sorted(currencies),
        "critical_false_acceptance_count": sum(
            r["critical_false_acceptance"] for r in records
        ),
        "verification_defects": sum(int(r.get("verification_defects", 0)) for r in records),
        "exact_solver_calls": sum(int(r.get("exact_solver_calls", 0)) for r in records),
        "manual_corrections": sum(int(r.get("manual_corrections", 0)) for r in records),
        "recomputed_tasks": sum(int(r.get("recomputed_tasks", 0)) for r in records),
        "reused_tasks": sum(int(r.get("reused_tasks", 0)) for r in records),
        "abstentions": sum(int(r.get("abstentions", 0)) for r in records),
        "horizon_resets": sum(int(r.get("horizon_resets", 0)) for r in records),
        "fallbacks": sum(int(r.get("fallbacks", 0)) for r in records),
    }


def analyze(records: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[record["arm"]].append(record)

    summaries = {arm: summarize_arm(grouped[arm]) for arm in ARMS if grouped[arm]}
    control = summaries.get("control")
    treatment = summaries.get("treatment")
    relative_improvement = None
    if control and treatment:
        control_h = control["human_hours_per_accepted_deliverable_aggregate"]
        treatment_h = treatment["human_hours_per_accepted_deliverable_aggregate"]
        if control_h is not None and treatment_h is not None and control_h > 0:
            relative_improvement = (control_h / treatment_h) - 1.0

    critical_events = sum(r["critical_false_acceptance"] for r in records)
    return {
        "benchmark_id": "TB-PROD-001",
        "record_count": len(records),
        "arms": summaries,
        "relative_reduction_in_human_hours_per_accepted_deliverable": (
            round(relative_improvement, 6) if relative_improvement is not None else None
        ),
        "productivity_claim_status": (
            "blocked_critical_false_acceptance" if critical_events else "descriptive_only"
        ),
        "interpretation": (
            "A critical false acceptance was recorded; investigate and do not make a "
            "productivity claim until resolved."
            if critical_events else
            "Descriptive pilot statistics only. Interpret with run-level results, "
            "uncertainty, quality outcomes and protocol limitations."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSONL file containing one run record per line")
    parser.add_argument("--output", type=Path, help="Optional path for the JSON summary")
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
