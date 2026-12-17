"""Run-mode, artifact-status, manifest and retraining audit contracts.

Run mode labels the execution context; it never changes engineering gate logic.
This module does not itself generate or release BoQ/schedule files.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
import json
import math
import re
from typing import Any, Mapping

from .template_routing import TemplateVerdict


class RunMode(StrEnum):
    SHADOW = "shadow"
    CERTIFIED_PILOT = "certified_pilot"


class ArtifactStatus(StrEnum):
    SHADOW_ONLY = "SHADOW_ONLY"
    DRAFT_UNVERIFIED = "DRAFT_UNVERIFIED"
    CERTIFIED = "CERTIFIED"


class RetrainingBucket(StrEnum):
    ABSTAIN_ISOLATED = "abstain_isolated"
    VERIFIED_FAIL = "verified_fail"
    PASS_PENDING_AUDIT = "pass_pending_audit"
    RETRAIN_ELIGIBLE = "retrain_eligible"


def stamp_artifact_status(
    run_mode: RunMode,
    verdict: TemplateVerdict,
    *,
    template_approved_for_pilot: bool,
) -> ArtifactStatus:
    """CERTIFIED requires pilot mode, a PASS, and trusted template approval."""
    if not isinstance(run_mode, RunMode):
        raise ValueError("run_mode must be a RunMode value")
    if not isinstance(verdict, TemplateVerdict):
        raise ValueError("verdict must be a TemplateVerdict value")
    if not isinstance(template_approved_for_pilot, bool):
        raise ValueError("template approval must be boolean")
    if run_mode is RunMode.SHADOW:
        return ArtifactStatus.SHADOW_ONLY
    if (
        run_mode is RunMode.CERTIFIED_PILOT
        and template_approved_for_pilot
        and verdict is TemplateVerdict.PASS
    ):
        return ArtifactStatus.CERTIFIED
    return ArtifactStatus.DRAFT_UNVERIFIED


def retraining_bucket(
    verdict: TemplateVerdict,
    *,
    human_audited: bool,
) -> RetrainingBucket:
    """ABSTAIN is isolated; only PASS plus explicit human audit is eligible."""
    if not isinstance(verdict, TemplateVerdict):
        raise ValueError("verdict must be a TemplateVerdict value")
    if not isinstance(human_audited, bool):
        raise ValueError("human_audited must be boolean")
    if verdict is TemplateVerdict.ABSTAIN:
        return RetrainingBucket.ABSTAIN_ISOLATED
    if verdict is TemplateVerdict.FAIL:
        return RetrainingBucket.VERIFIED_FAIL
    if human_audited:
        return RetrainingBucket.RETRAIN_ELIGIBLE
    return RetrainingBucket.PASS_PENDING_AUDIT


@dataclass(frozen=True)
class ArtifactRow:
    artifact_id: str
    item_id: str
    verdict: TemplateVerdict
    artifact_status: ArtifactStatus
    retraining_bucket: RetrainingBucket
    quantities: Mapping[str, float]
    manifest_sha256: str | None = None


@dataclass(frozen=True)
class RunAudit:
    run_id: str
    run_mode: RunMode
    template_id: str
    template_version: str
    contract_sha256: str
    implementation_sha256: str
    input_sha256: str
    manifest_sha256: str
    artifact_rows: tuple[ArtifactRow, ...]
    telemetry: Mapping[str, Any]


def _digest(value: str, field: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")


def _canonical_sha256(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def finalize_run(
    *,
    run_id: str,
    run_mode: RunMode,
    template_id: str,
    template_version: str,
    contract_sha256: str,
    implementation_sha256: str,
    input_sha256: str,
    scope_slack_config: Mapping[str, Any],
    item_results: tuple[Mapping[str, Any], ...],
    template_approved_for_pilot: bool,
    human_audited_item_ids: frozenset[str] = frozenset(),
    human_review_hours: float = 0.0,
) -> RunAudit:
    """Create immutable audit rows and a run manifest over inputs, controls and outcomes.

    Each item result requires item_id, verdict, and quantities. Quantities are
    withheld from CERTIFIED rows unless all certification preconditions hold.
    The returned hash covers the complete row statuses and retraining buckets.
    """
    if not isinstance(run_mode, RunMode):
        raise ValueError("run_mode must be RunMode.SHADOW or RunMode.CERTIFIED_PILOT")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id is required")
    if not isinstance(template_id, str) or not template_id.strip():
        raise ValueError("template_id is required")
    if not isinstance(template_version, str) or not template_version.strip():
        raise ValueError("template_version is required")
    for name, value in (
        ("contract_sha256", contract_sha256),
        ("implementation_sha256", implementation_sha256),
        ("input_sha256", input_sha256),
    ):
        _digest(value, name)
    if not isinstance(template_approved_for_pilot, bool):
        raise ValueError("template_approved_for_pilot must be boolean")
    if not isinstance(human_review_hours, (int, float)) or isinstance(human_review_hours, bool):
        raise ValueError("human_review_hours must be numeric")
    if not math.isfinite(human_review_hours) or human_review_hours < 0:
        raise ValueError("human_review_hours must be finite and non-negative")
    if not isinstance(scope_slack_config, Mapping):
        raise ValueError("scope_slack_config must be a mapping")
    if not isinstance(item_results, tuple) or not item_results:
        raise ValueError("item_results must be a non-empty tuple; empty runs are not certified")
    if not isinstance(human_audited_item_ids, frozenset):
        raise ValueError("human_audited_item_ids must be a frozenset")

    rows_without_manifest: list[ArtifactRow] = []
    counts = {v.value: 0 for v in TemplateVerdict}
    causes: dict[str, int] = {}
    for item in item_results:
        if not isinstance(item, Mapping):
            raise ValueError("each item result must be a mapping")
        item_id = item.get("item_id")
        verdict = item.get("verdict")
        quantities = item.get("quantities", {})
        reasons = item.get("reasons", ())
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("each item requires a non-empty item_id")
        if not isinstance(verdict, TemplateVerdict):
            raise ValueError("each item verdict must be TemplateVerdict")
        if not isinstance(quantities, Mapping):
            raise ValueError("item quantities must be a mapping")
        clean_quantities: dict[str, float] = {}
        for name, value in quantities.items():
            if not isinstance(name, str) or not name or isinstance(value, bool):
                raise ValueError("quantity names and values are invalid")
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("quantities must be finite numeric values")
            clean_quantities[name] = float(value)
        if not isinstance(reasons, (tuple, list)) or any(not isinstance(x, str) for x in reasons):
            raise ValueError("reasons must be a sequence of strings")

        status = stamp_artifact_status(
            run_mode, verdict,
            template_approved_for_pilot=template_approved_for_pilot,
        )
        bucket = retraining_bucket(
            verdict, human_audited=item_id in human_audited_item_ids,
        )
        # Draft and shadow rows retain quantities for comparison and review.
        # Exporters must enforce artifact_status before any project release.
        rows_without_manifest.append(ArtifactRow(
            artifact_id=f"{run_id}:{item_id}",
            item_id=item_id,
            verdict=verdict,
            artifact_status=status,
            retraining_bucket=bucket,
            quantities=clean_quantities,
        ))
        counts[verdict.value] += 1
        if verdict is TemplateVerdict.ABSTAIN:
            for reason in reasons or ("UNSPECIFIED_ABSTAIN",):
                causes[reason] = causes.get(reason, 0) + 1

    item_ids = [row.item_id for row in rows_without_manifest]
    if len(item_ids) != len(set(item_ids)):
        raise ValueError("item_id values must be unique within a run")
    total = len(rows_without_manifest)
    pass_count = counts[TemplateVerdict.PASS.value]
    abstain_count = counts[TemplateVerdict.ABSTAIN.value]
    fail_count = counts[TemplateVerdict.FAIL.value]
    manifest_body = {
        "schema": "tessera.run_manifest.v1",
        "run_id": run_id,
        "run_mode": run_mode.value,
        "template": {
            "template_id": template_id,
            "template_version": template_version,
            "contract_sha256": contract_sha256,
            "implementation_sha256": implementation_sha256,
            "approved_for_certified_pilot": template_approved_for_pilot,
        },
        "input_sha256": input_sha256,
        "scope_slack_config": dict(scope_slack_config),
        "items": [
            {
                "artifact_id": row.artifact_id,
                "item_id": row.item_id,
                "verdict": row.verdict.value,
                "artifact_status": row.artifact_status.value,
                "retraining_bucket": row.retraining_bucket.value,
                "quantities": dict(row.quantities),
            }
            for row in rows_without_manifest
        ],
    }
    manifest_sha256 = _canonical_sha256(manifest_body)
    rows = tuple(
        ArtifactRow(
            artifact_id=row.artifact_id,
            item_id=row.item_id,
            verdict=row.verdict,
            artifact_status=row.artifact_status,
            retraining_bucket=row.retraining_bucket,
            quantities=row.quantities,
            manifest_sha256=manifest_sha256,
        )
        for row in rows_without_manifest
    )
    telemetry = {
        "item_count": total,
        "coverage_rate": (total - abstain_count) / total,
        "pass_rate": pass_count / total,
        "abstain_rate": abstain_count / total,
        "fail_rate": fail_count / total,
        "abstain_causes": dict(sorted(causes.items())),
        "human_review_hours": float(human_review_hours),
        "certified_row_count": sum(row.artifact_status is ArtifactStatus.CERTIFIED for row in rows),
    }
    return RunAudit(
        run_id=run_id,
        run_mode=run_mode,
        template_id=template_id,
        template_version=template_version,
        contract_sha256=contract_sha256,
        implementation_sha256=implementation_sha256,
        input_sha256=input_sha256,
        manifest_sha256=manifest_sha256,
        artifact_rows=rows,
        telemetry=telemetry,
    )
