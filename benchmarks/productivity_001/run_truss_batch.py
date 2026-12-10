"""Execute a frozen TB-PROD-001 candidate set through Tessera's truss workflow.

Human active time and engineer acceptance are explicit inputs; the runner never
infers professional approval from a numerical verification PASS.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import uuid

from tessera_core.production import PROJECT_SCHEMA, TrussProductionWorkflow
from tessera_core.versioning import ProjectVersionStore
from tessera_core.assurance import stable_digest


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_snapshot(candidate: dict) -> dict:
    structure = {
        "span_m": candidate["span_m"],
        "rise_m": candidate["rise_m"],
        "area_m2": candidate["area_m2"],
        "elastic_modulus_pa": candidate.get("elastic_modulus_pa", 200e9),
        "steel_density_kg_m3": candidate.get("steel_density_kg_m3", 7850.0),
    }
    load_case = {
        "load_N": candidate["load_N"],
        "load_node": 3,
        "direction": "GLOBAL_Y_NEGATIVE",
    }
    # Intentionally do not call make_truss_snapshot here: invalid cases must
    # enter the same workflow and be rejected by its model-validation task.
    return {
        "schema": PROJECT_SCHEMA,
        "objects": {
            "TRUSS-STRUCTURE": {
                "object_type": "STRUCTURAL_SYSTEM",
                "payload": structure,
            },
            "LOAD-CASE-01": {
                "object_type": "LOAD_CASE",
                "payload": load_case,
            },
        },
    }


def run_candidates(candidates: list[dict], database_path: str) -> dict:
    store = ProjectVersionStore(database_path)
    outcomes = []
    aggregate_calls = {
        "solver": 0, "reference": 0, "cal": 0, "evidence": 0, "report": 0,
    }
    evidence_digests = []
    try:
        for candidate in candidates:
            candidate_id = candidate["candidate_id"]
            project_id = f"TBP001-{candidate_id}-{uuid.uuid4().hex[:8]}"
            run_id = f"{project_id}-RUN"
            revision_id = store.create_project(
                project_id,
                make_snapshot(candidate),
                author="TB-PROD-001",
                message=f"Benchmark candidate {candidate_id}",
            )
            workflow = TrussProductionWorkflow(store, project_id)
            started = time.perf_counter()
            result = workflow.run(revision_id, run_id)
            elapsed = time.perf_counter() - started
            report = result["report"]
            counts = result["call_counts"]
            for key in aggregate_calls:
                aggregate_calls[key] += counts.get(key, 0)
            if report and report.get("evidence_sha256"):
                evidence_digests.append(report["evidence_sha256"])
            expected_valid = candidate.get("case_class") != "deliberately_invalid"
            outcome_correct = (report is not None) == expected_valid
            outcomes.append({
                "candidate_id": candidate_id,
                "case_class": candidate.get("case_class", "unspecified"),
                "expected_valid": expected_valid,
                "passed_computational_workflow": report is not None,
                "outcome_correct": outcome_correct,
                "task_states": result["task_states"],
                "failure_details": result["failure_details"],
                "call_counts": counts,
                "elapsed_seconds": elapsed,
                "revision_id": revision_id,
                "evidence_sha256": report.get("evidence_sha256") if report else None,
                "approval_status": report.get("approval_status") if report else None,
            })
    finally:
        store.close()
    return {
        "candidate_count": len(outcomes),
        "candidate_pass_count": sum(x["outcome_correct"] for x in outcomes),
        "candidate_fail_count": sum(not x["outcome_correct"] for x in outcomes),
        "candidate_computed_count": sum(x["passed_computational_workflow"] for x in outcomes),
        "task_call_counts": aggregate_calls,
        "candidate_outcomes": outcomes,
        "evidence_set_sha256": stable_digest(evidence_digests),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--database", default=":memory:")
    parser.add_argument("--arm", choices=("control", "treatment"), default="treatment")
    parser.add_argument("--repetition", type=int, default=1)
    parser.add_argument("--human-minutes", type=float, required=True,
                        help="Manually measured active human time; do not estimate.")
    parser.add_argument("--accepted-deliverables", type=int, required=True,
                        help="Engineer-reviewed accepted outputs; may be zero.")
    parser.add_argument("--compute-cost", type=float, required=True)
    parser.add_argument("--rework-cost", type=float, required=True)
    parser.add_argument("--currency", default="USD")
    parser.add_argument("--currency-per-hour-rate", type=float)
    parser.add_argument("--operator-id", required=True,
                        help="Pseudonymous operator ID; do not use personal identifiers.")
    parser.add_argument("--agent-model", default=None)
    parser.add_argument("--workflow-version", default="Tessera-M3-0.1")
    parser.add_argument("--ruleset-fingerprint", default=None)
    parser.add_argument("--critical-false-acceptance", action="store_true")
    parser.add_argument("--results-output", type=Path, required=True)
    parser.add_argument("--record-output", type=Path, required=True)
    args = parser.parse_args()

    if args.repetition < 1 or args.human_minutes < 0 or args.accepted_deliverables < 0:
        parser.error("repetition must be positive; time and accepted count must be non-negative")
    if args.compute_cost < 0 or args.rework_cost < 0:
        parser.error("costs must be non-negative")
    if args.currency_per_hour_rate is not None and args.currency_per_hour_rate <= 0:
        parser.error("currency-per-hour-rate must be positive")

    input_payload = json.loads(args.candidates.read_text(encoding="utf-8"))
    if input_payload.get("benchmark_id") != "TB-PROD-001":
        parser.error("candidate file is not a TB-PROD-001 dataset")
    candidates = input_payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        parser.error("candidate file must contain a non-empty candidates list")

    started_at = utc_now()
    started = time.perf_counter()
    result = run_candidates(candidates, args.database)
    wall_seconds = time.perf_counter() - started
    ended_at = utc_now()

    # Acceptance is supplied by the engineer after review, not inferred from
    # solver success. Correct rejection of deliberately invalid inputs is a
    # successful benchmark outcome, not a failed batch.
    if args.accepted_deliverables > result["candidate_computed_count"]:
        parser.error("accepted-deliverables cannot exceed computationally completed candidates")
    record = {
        "benchmark_id": "TB-PROD-001",
        "benchmark_version": "0.1",
        "arm": args.arm,
        "repetition": args.repetition,
        "run_id": f"TBP001-{args.arm}-{uuid.uuid4().hex}",
        "run_status": "completed" if result["candidate_fail_count"] == 0 else "failed",
        "operator_id": args.operator_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "human_minutes": args.human_minutes,
        "accepted_deliverables": args.accepted_deliverables,
        "compute_cost": args.compute_cost,
        "rework_cost": args.rework_cost,
        "currency": args.currency,
        "currency_per_hour_conversion_rate": args.currency_per_hour_rate,
        "critical_false_acceptance": args.critical_false_acceptance,
        "candidate_count": result["candidate_count"],
        "candidate_pass_count": result["candidate_pass_count"],
        "candidate_fail_count": result["candidate_fail_count"],
        "candidate_computed_count": result["candidate_computed_count"],
        "wall_seconds": wall_seconds,
        "exact_solver_calls": result["task_call_counts"]["solver"],
        "independent_reference_calls": result["task_call_counts"]["reference"],
        "verification_calls": result["task_call_counts"]["cal"],
        "evidence_calls": result["task_call_counts"]["evidence"],
        "report_calls": result["task_call_counts"]["report"],
        "input_fingerprint": stable_digest(input_payload),
        "workflow_version": args.workflow_version,
        "agent_model": args.agent_model,
        "ruleset_fingerprint": args.ruleset_fingerprint,
        "evidence_digest": result["evidence_set_sha256"],
        "notes": "Computational workflow outcomes only; engineer acceptance entered separately.",
    }
    args.results_output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    args.record_output.parent.mkdir(parents=True, exist_ok=True)
    with args.record_output.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
    print(json.dumps({
        "candidate_count": result["candidate_count"],
        "candidate_pass_count": result["candidate_pass_count"],
        "candidate_fail_count": result["candidate_fail_count"],
        "wall_seconds": round(wall_seconds, 6),
        "run_status": record["run_status"],
        "results_output": str(args.results_output),
        "record_output": str(args.record_output),
    }, indent=2))
    return 0 if record["run_status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
