"""Detached engineering approval records.

An IR's assurance flags are descriptive state only. They are not an approval
credential. This module validates a detached approval record against the exact
IR hash, source revision, project and approval scope, then delegates signature
and engineer-identity trust to an application-owned verifier.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class EngineeringApprovalRecord:
    project_id: str
    ir_sha256: str
    source_revision: str
    engineer_id: str
    approval_scope: str
    issued_at: str
    key_id: str
    signature: str

    def __post_init__(self) -> None:
        for name in (
            "project_id", "source_revision", "engineer_id",
            "approval_scope", "issued_at", "key_id", "signature",
        ):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be blank")
        if not _SHA256.fullmatch(self.ir_sha256):
            raise ValueError("ir_sha256 must be a lowercase SHA-256 digest")
        try:
            timestamp = datetime.fromisoformat(self.issued_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("issued_at must be an ISO-8601 timestamp") from exc
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("issued_at must include a timezone")

    def signing_payload(self) -> bytes:
        """Canonical bytes covered by the detached digital signature."""
        payload = {
            "approval_scope": self.approval_scope,
            "engineer_id": self.engineer_id,
            "ir_sha256": self.ir_sha256,
            "issued_at": self.issued_at,
            "key_id": self.key_id,
            "project_id": self.project_id,
            "source_revision": self.source_revision,
        }
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class ApprovalVerification:
    verified: bool
    reason: str


SignatureVerifier = Callable[[str, bytes, str], bool]


def verify_engineering_approval(
    record: EngineeringApprovalRecord,
    *,
    expected_project_id: str,
    expected_ir_sha256: str,
    expected_source_revision: str,
    required_scope: str,
    signature_verifier: SignatureVerifier,
) -> ApprovalVerification:
    """Verify binding and signature using a trusted application verifier.

    The supplied verifier must resolve key_id to an authorized engineer identity,
    verify the signature, enforce key validity/revocation, and reject identities
    without authority for the requested approval scope. A boolean supplied by an
    IR or user payload is never accepted as verification.
    """
    if record.project_id != expected_project_id:
        return ApprovalVerification(False, "PROJECT_BINDING_MISMATCH")
    if record.ir_sha256 != expected_ir_sha256:
        return ApprovalVerification(False, "IR_HASH_BINDING_MISMATCH")
    if record.source_revision != expected_source_revision:
        return ApprovalVerification(False, "SOURCE_REVISION_BINDING_MISMATCH")
    if record.approval_scope != required_scope:
        return ApprovalVerification(False, "APPROVAL_SCOPE_MISMATCH")
    try:
        valid = signature_verifier(
            record.key_id, record.signing_payload(), record.signature
        )
    except Exception:
        return ApprovalVerification(False, "SIGNATURE_VERIFIER_ERROR")
    if not valid:
        return ApprovalVerification(False, "SIGNATURE_OR_IDENTITY_NOT_TRUSTED")
    return ApprovalVerification(True, "APPROVAL_VERIFIED")
