"""Fail-closed release boundary for engineering artifacts.

This module decides whether selected CAL-audited rows may cross an export
boundary. It does not create or sign professional approvals and does not
replace the trusted template registry, CAL evidence verifier, or EoR.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Iterable

from .run_audit import ArtifactStatus, RunAudit, RunMode


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class EvidenceStatus(StrEnum):
    VERIFIED = "VERIFIED"
    INVALID = "INVALID"
    STALE = "STALE"


@dataclass(frozen=True)
class ApprovalRecord:
    role: str
    status: ApprovalStatus
    approver_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or not self.role.strip():
            raise ValueError("approval role is required")
        if not isinstance(self.approver_id, str) or not self.approver_id.strip():
            raise ValueError("approver_id is required")
        if not isinstance(self.status, ApprovalStatus):
            raise TypeError("approval status must be ApprovalStatus")


@dataclass(frozen=True)
class ReleasePolicy:
    """Trusted release configuration supplied by the office registry."""

    approved_template_versions: frozenset[tuple[str, str]]
    required_approval_roles: frozenset[str]

    def __post_init__(self) -> None:
        if not self.approved_template_versions:
            raise ValueError("at least one approved template version is required")
        if any(
            not isinstance(pair, tuple) or len(pair) != 2
            or not all(isinstance(part, str) and part.strip() for part in pair)
            for pair in self.approved_template_versions
        ):
            raise ValueError("approved template versions must be (template_id, version) pairs")
        if any(not isinstance(role, str) or not role.strip() for role in self.required_approval_roles):
            raise ValueError("required approval roles must be non-empty strings")


@dataclass(frozen=True)
class ReleaseDecision:
    allowed: bool
    selected_artifact_ids: tuple[str, ...]
    reasons: tuple[str, ...]


def authorize_export(
    audit: RunAudit,
    *,
    selected_artifact_ids: Iterable[str],
    policy: ReleasePolicy,
    approvals: Iterable[ApprovalRecord],
    evidence_status: EvidenceStatus,
    revision_is_current: bool,
) -> ReleaseDecision:
    """Authorize export only when every selected row and prerequisite passes.

    policy, evidence_status, and revision_is_current must be supplied by
    trusted registry/CAL/revision services, not an ML proposal or file payload.
    """
    selected = tuple(selected_artifact_ids)
    reasons: list[str] = []

    if not selected or any(not isinstance(item, str) or not item.strip() for item in selected):
        return ReleaseDecision(False, selected, ("EMPTY_OR_INVALID_SELECTION",))
    if len(selected) != len(set(selected)):
        return ReleaseDecision(False, selected, ("DUPLICATE_ARTIFACT_SELECTION",))
    if not isinstance(audit, RunAudit) or not isinstance(policy, ReleasePolicy):
        return ReleaseDecision(False, selected, ("INVALID_RELEASE_CONTEXT",))
    if not isinstance(evidence_status, EvidenceStatus):
        return ReleaseDecision(False, selected, ("INVALID_EVIDENCE_STATUS",))
    if not isinstance(revision_is_current, bool):
        return ReleaseDecision(False, selected, ("INVALID_REVISION_STATUS",))

    if audit.run_mode is not RunMode.CERTIFIED_PILOT:
        reasons.append("RUN_NOT_CERTIFIED_PILOT")
    if (audit.template_id, audit.template_version) not in policy.approved_template_versions:
        reasons.append("TEMPLATE_VERSION_NOT_APPROVED")
    if evidence_status is not EvidenceStatus.VERIFIED:
        reasons.append(f"EVIDENCE_{evidence_status.value}")
    if not revision_is_current:
        reasons.append("SOURCE_REVISION_STALE")

    rows_by_id = {row.artifact_id: row for row in audit.artifact_rows}
    missing = sorted(set(selected) - set(rows_by_id))
    if missing:
        reasons.append("UNKNOWN_ARTIFACT_IDS:" + ",".join(missing))

    for artifact_id in selected:
        row = rows_by_id.get(artifact_id)
        if row is None:
            continue
        if row.artifact_status is not ArtifactStatus.CERTIFIED:
            reasons.append(f"ARTIFACT_NOT_CERTIFIED:{artifact_id}")
        if row.manifest_sha256 != audit.manifest_sha256:
            reasons.append(f"MANIFEST_MISMATCH:{artifact_id}")

    approval_list = tuple(approvals)
    if any(not isinstance(item, ApprovalRecord) for item in approval_list):
        reasons.append("INVALID_APPROVAL_RECORD")
    else:
        by_role: dict[str, list[ApprovalRecord]] = {}
        for approval in approval_list:
            by_role.setdefault(approval.role, []).append(approval)
        for role in sorted(policy.required_approval_roles):
            records = by_role.get(role, [])
            if not records:
                reasons.append(f"APPROVAL_MISSING:{role}")
            elif any(item.status is ApprovalStatus.REJECTED for item in records):
                reasons.append(f"APPROVAL_REJECTED:{role}")
            elif not any(item.status is ApprovalStatus.APPROVED for item in records):
                reasons.append(f"APPROVAL_PENDING:{role}")

    return ReleaseDecision(not reasons, selected, tuple(reasons))
