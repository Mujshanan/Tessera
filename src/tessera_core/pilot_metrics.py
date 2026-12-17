"""Pilot KPI aggregation for GHRS-SCALE run audits.

This module computes operational metrics without changing engineering verdicts.
Reference outcomes must come from an independent, trusted verification path.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import re
from typing import Any, Mapping, Sequence

from .run_audit import RunAudit, RunMode
from .template_routing import TemplateVerdict


@dataclass(frozen=True)
class PilotMetrics:
    run_id: str
    run_mode: RunMode
    template_id: str
    template_version: str
    source_manifest_sha256: str
    metrics_sha256: str
    values: Mapping[str, Any]


def _finite_nonnegative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} must be finite and non-negative")
    return float(value)


def _percentile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(1, math.ceil(q * len(ordered))) - 1]


def build_pilot_metrics(
    run: RunAudit,
    *,
    item_audits: Sequence[Mapping[str, Any]],
    baseline_manual_hours: float | None = None,
    pilot_setup_hours: float = 0.0,
    exception_triage_hours: float = 0.0,
    verification_hours: float = 0.0,
    manifest_audit_hours: float = 0.0,
) -> PilotMetrics:
    """Build metrics for one run, preserving run_mode/template stratification.

    Each item_audit has item_id, reference_audited, reference_verdict and
    optionally review_minutes. An audited PASS is false-feasible if the
    independent reference verdict is FAIL or ABSTAIN. Missing audits are not
    counted as safe: false_feasible_rate is None when no PASS is audited.
    """
    if not isinstance(run, RunAudit):
        raise ValueError("run must be a RunAudit")
    hours = {
        "pilot_setup_hours": _finite_nonnegative(pilot_setup_hours, "pilot_setup_hours"),
        "exception_triage_hours": _finite_nonnegative(exception_triage_hours, "exception_triage_hours"),
        "verification_hours": _finite_nonnegative(verification_hours, "verification_hours"),
        "manifest_audit_hours": _finite_nonnegative(manifest_audit_hours, "manifest_audit_hours"),
    }
    baseline = None if baseline_manual_hours is None else _finite_nonnegative(
        baseline_manual_hours, "baseline_manual_hours"
    )
    expected_ids = {row.item_id for row in run.artifact_rows}
    audit_by_id: dict[str, Mapping[str, Any]] = {}
    for record in item_audits:
        if not isinstance(record, Mapping):
            raise ValueError("each item audit must be a mapping")
        item_id = record.get("item_id")
        if not isinstance(item_id, str) or item_id not in expected_ids:
            raise ValueError("item audit references unknown item_id")
        if item_id in audit_by_id:
            raise ValueError("duplicate item audit")
        audited = record.get("reference_audited", False)
        if not isinstance(audited, bool):
            raise ValueError("reference_audited must be boolean")
        ref = record.get("reference_verdict")
        if audited and not isinstance(ref, TemplateVerdict):
            raise ValueError("audited item requires an independent TemplateVerdict")
        if audited:
            verifier_id = record.get("reference_verifier_id")
            evidence_sha256 = record.get("reference_evidence_sha256")
            if not isinstance(verifier_id, str) or not verifier_id.strip():
                raise ValueError("audited item requires reference_verifier_id")
            if not isinstance(evidence_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", evidence_sha256) is None:
                raise ValueError("audited item requires a valid reference_evidence_sha256")
        elif ref is not None or record.get("reference_verifier_id") is not None or record.get("reference_evidence_sha256") is not None:
            raise ValueError("reference evidence fields require reference_audited=True")
        audit_by_id[item_id] = record

    passes = [row for row in run.artifact_rows if row.verdict is TemplateVerdict.PASS]
    abstains = sum(row.verdict is TemplateVerdict.ABSTAIN for row in run.artifact_rows)
    fails = sum(row.verdict is TemplateVerdict.FAIL for row in run.artifact_rows)
    audited_passes = [
        row for row in passes
        if audit_by_id.get(row.item_id, {}).get("reference_audited") is True
    ]
    resolved_reference_passes = [
        row for row in audited_passes
        if audit_by_id[row.item_id]["reference_verdict"] is not TemplateVerdict.ABSTAIN
    ]
    false_feasible = sum(
        audit_by_id[row.item_id]["reference_verdict"] is TemplateVerdict.FAIL
        for row in resolved_reference_passes
    )
    unresolved_reference_count = sum(
        audit_by_id[row.item_id]["reference_verdict"] is TemplateVerdict.ABSTAIN
        for row in audited_passes
    )
    review_times: dict[str, list[float]] = {"ABSTAIN": [], "FAIL": []}
    for row in run.artifact_rows:
        record = audit_by_id.get(row.item_id, {})
        if "review_minutes" not in record:
            continue
        minutes = _finite_nonnegative(record["review_minutes"], "review_minutes")
        if row.verdict is TemplateVerdict.ABSTAIN:
            review_times["ABSTAIN"].append(minutes)
        elif row.verdict is TemplateVerdict.FAIL:
            review_times["FAIL"].append(minutes)

    total = len(run.artifact_rows)
    if total == 0:
        raise ValueError("empty run has no pilot KPI denominator")
    certified = sum(row.artifact_status.value == "CERTIFIED" for row in run.artifact_rows)
    human_review_hours = _finite_nonnegative(
        run.telemetry.get("human_review_hours", 0.0), "human_review_hours"
    )
    pilot_hours = sum(hours.values()) + human_review_hours
    reference_audit_records = [
        {
            "run_id": run.run_id,
            "item_id": row.item_id,
            "reference_verdict": audit_by_id[row.item_id]["reference_verdict"].value,
            "reference_verifier_id": audit_by_id[row.item_id]["reference_verifier_id"],
            "reference_evidence_sha256": audit_by_id[row.item_id]["reference_evidence_sha256"],
        }
        for row in audited_passes
    ]
    escalation_review_records = [
        {
            "run_id": run.run_id,
            "item_id": row.item_id,
            "verdict": row.verdict.value,
            "review_minutes": float(audit_by_id[row.item_id]["review_minutes"]),
        }
        for row in run.artifact_rows
        if row.item_id in audit_by_id
        and row.verdict in (TemplateVerdict.ABSTAIN, TemplateVerdict.FAIL)
        and "review_minutes" in audit_by_id[row.item_id]
    ]
    values = {
        "item_count": total,
        "pass_count": len(passes),
        "abstain_count": abstains,
        "fail_count": fails,
        "certified_count": certified,
        "coverage_rate": (total - abstains) / total,
        "pass_rate": len(passes) / total,
        "certified_pass_rate": certified / total if run.run_mode is RunMode.CERTIFIED_PILOT else None,
        "abstain_rate": abstains / total,
        "fail_rate": fails / total,
        "abstain_causes": dict(run.telemetry.get("abstain_causes", {})),
        "false_feasible_count": false_feasible,
        "false_feasible_audited_pass_count": len(resolved_reference_passes),
        "reference_resolved_pass_count": len(resolved_reference_passes),
        "reference_unresolved_pass_count": unresolved_reference_count,
        "reference_audit_coverage": len(audited_passes) / len(passes) if passes else None,
        "reference_audit_records": reference_audit_records,
        "escalation_review_records": escalation_review_records,
        "false_feasible_rate": false_feasible / len(resolved_reference_passes) if resolved_reference_passes else None,
        "false_feasible_status": "MEASURED" if resolved_reference_passes else "NOT_MEASURED",
        "escalation_resolution_minutes": {
            verdict: {
                "count": len(times),
                "median": _percentile(times, 0.50),
                "p95": _percentile(times, 0.95),
            }
            for verdict, times in review_times.items()
        },
        "baseline_manual_hours": baseline,
        "pilot_hours": {**hours, "human_review": human_review_hours, "total": pilot_hours},
        "net_review_hours_saved": baseline - pilot_hours if baseline is not None else None,
        "abstain_retraining_contamination_count": sum(
            row.verdict is TemplateVerdict.ABSTAIN
            and row.retraining_bucket.value == "retrain_eligible"
            for row in run.artifact_rows
        ),
        "artifact_integrity": (
            re.fullmatch(r"[0-9a-f]{64}", run.manifest_sha256) is not None
            and all(row.manifest_sha256 == run.manifest_sha256 for row in run.artifact_rows)
        ),
        "stratification": {
            "run_mode": run.run_mode.value,
            "template_id": run.template_id,
            "template_version": run.template_version,
        },
    }
    body = {
        "schema": "ghrs_scale.pilot_metrics.v1",
        "run_id": run.run_id,
        "source_manifest_sha256": run.manifest_sha256,
        "values": values,
    }
    digest = sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")).hexdigest()
    return PilotMetrics(
        run_id=run.run_id,
        run_mode=run.run_mode,
        template_id=run.template_id,
        template_version=run.template_version,
        source_manifest_sha256=run.manifest_sha256,
        metrics_sha256=digest,
        values=values,
    )


@dataclass(frozen=True)
class PilotMetricsAggregate:
    run_mode: RunMode
    template_id: str
    template_version: str
    run_ids: tuple[str, ...]
    metrics_sha256: str
    values: Mapping[str, Any]


def aggregate_pilot_metrics(
    reports: Sequence[PilotMetrics],
) -> tuple[PilotMetricsAggregate, ...]:
    """Aggregate reports without pooling distinct run modes or template versions.

    Rates are recomputed from summed numerators and denominators. Timing
    percentiles are recomputed from item-level records, never averaged from
    per-run percentiles. If any run lacks a baseline, aggregate time saved is
    not measured for that stratum.
    """
    if not isinstance(reports, Sequence) or isinstance(reports, (str, bytes)) or not reports:
        raise ValueError("reports must be a non-empty sequence of PilotMetrics")
    if any(not isinstance(report, PilotMetrics) for report in reports):
        raise ValueError("every report must be PilotMetrics")
    run_ids = [report.run_id for report in reports]
    if len(run_ids) != len(set(run_ids)):
        raise ValueError("run_id values must be unique across aggregate input")

    groups: dict[tuple[RunMode, str, str], list[PilotMetrics]] = {}
    for report in reports:
        key = (report.run_mode, report.template_id, report.template_version)
        groups.setdefault(key, []).append(report)

    aggregates: list[PilotMetricsAggregate] = []
    for (run_mode, template_id, template_version), group in sorted(
        groups.items(), key=lambda item: (item[0][0].value, item[0][1], item[0][2])
    ):
        item_count = sum(int(r.values["item_count"]) for r in group)
        pass_count = sum(int(r.values["pass_count"]) for r in group)
        abstain_count = sum(int(r.values["abstain_count"]) for r in group)
        fail_count = sum(int(r.values["fail_count"]) for r in group)
        certified_count = sum(int(r.values["certified_count"]) for r in group)
        audited_resolved_passes = sum(int(r.values["reference_resolved_pass_count"]) for r in group)
        false_feasible_count = sum(int(r.values["false_feasible_count"]) for r in group)
        audited_passes = sum(len(r.values["reference_audit_records"]) for r in group)
        unresolved_reference_count = sum(
            int(r.values["reference_unresolved_pass_count"]) for r in group
        )
        causes: dict[str, int] = {}
        review_records: list[dict[str, Any]] = []
        reference_records: list[dict[str, Any]] = []
        for report in group:
            for cause, count in report.values["abstain_causes"].items():
                causes[cause] = causes.get(cause, 0) + int(count)
            review_records.extend(report.values["escalation_review_records"])
            reference_records.extend(report.values["reference_audit_records"])

        review_times = {
            verdict: [
                float(record["review_minutes"])
                for record in review_records if record["verdict"] == verdict
            ]
            for verdict in ("ABSTAIN", "FAIL")
        }
        pilot_components = (
            "setup", "exception_triage", "verification", "manifest_audit", "human_review"
        )
        source_component = {
            "setup": "pilot_setup_hours",
            "exception_triage": "exception_triage_hours",
            "verification": "verification_hours",
            "manifest_audit": "manifest_audit_hours",
            "human_review": "human_review",
        }
        pilot_hours = {
            component: sum(float(r.values["pilot_hours"][source_component[component]]) for r in group)
            for component in pilot_components
        }
        pilot_hours["total"] = sum(pilot_hours.values())
        baselines = [r.values["baseline_manual_hours"] for r in group]
        baseline_total = (
            sum(float(value) for value in baselines)
            if all(value is not None for value in baselines) else None
        )
        all_manifests_valid = all(r.values["artifact_integrity"] for r in group)
        values = {
            "run_count": len(group),
            "item_count": item_count,
            "pass_count": pass_count,
            "abstain_count": abstain_count,
            "fail_count": fail_count,
            "certified_count": certified_count,
            "coverage_rate": (item_count - abstain_count) / item_count,
            "pass_rate": pass_count / item_count,
            "certified_pass_rate": (
                certified_count / item_count
                if run_mode is RunMode.CERTIFIED_PILOT else None
            ),
            "abstain_rate": abstain_count / item_count,
            "fail_rate": fail_count / item_count,
            "abstain_causes": dict(sorted(causes.items())),
            "false_feasible_count": false_feasible_count,
            "false_feasible_audited_pass_count": audited_resolved_passes,
            "reference_resolved_pass_count": audited_resolved_passes,
            "reference_audit_coverage": audited_passes / pass_count if pass_count else None,
            "reference_unresolved_pass_count": unresolved_reference_count,
            "false_feasible_rate": (
                false_feasible_count / audited_resolved_passes
                if audited_resolved_passes else None
            ),
            "false_feasible_status": (
                "MEASURED" if audited_resolved_passes else "NOT_MEASURED"
            ),
            "reference_audit_records": sorted(
                reference_records, key=lambda record: (record["run_id"], record["item_id"])
            ),
            "escalation_review_records": sorted(
                review_records, key=lambda record: (record["verdict"], record["run_id"], record["item_id"])
            ),
            "escalation_resolution_minutes": {
                verdict: {
                    "count": len(times),
                    "median": _percentile(times, 0.50),
                    "p95": _percentile(times, 0.95),
                }
                for verdict, times in review_times.items()
            },
            "baseline_manual_hours": baseline_total,
            "pilot_hours": pilot_hours,
            "net_review_hours_saved": (
                baseline_total - pilot_hours["total"]
                if baseline_total is not None else None
            ),
            "abstain_retraining_contamination_count": sum(
                int(r.values["abstain_retraining_contamination_count"])
                for r in group
            ),
            "artifact_integrity": all_manifests_valid,
            "source_manifest_sha256s": sorted(
                r.source_manifest_sha256 for r in group
            ),
            "stratification": {
                "run_mode": run_mode.value,
                "template_id": template_id,
                "template_version": template_version,
            },
        }
        body = {
            "schema": "ghrs_scale.pilot_metrics_aggregate.v1",
            "run_ids": sorted(r.run_id for r in group),
            "source_metrics_sha256s": sorted(r.metrics_sha256 for r in group),
            "values": values,
        }
        digest = sha256(json.dumps(
            body, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")).hexdigest()
        aggregates.append(PilotMetricsAggregate(
            run_mode=run_mode,
            template_id=template_id,
            template_version=template_version,
            run_ids=tuple(sorted(r.run_id for r in group)),
            metrics_sha256=digest,
            values=values,
        ))
    return tuple(aggregates)
