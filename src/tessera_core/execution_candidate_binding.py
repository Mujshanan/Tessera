"""Hash-bound bridge between execution envelopes and CandidateManifest records.

The bridge is deliberately additive: it does not change Execution Envelope 0.1
or the CandidateManifest lifecycle schema. Missing or unverifiable provenance
is UNKNOWN; this module never manufactures a manifest binding.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any, Mapping

from .execution_envelope import verify_execution_envelope


SCHEMA_ID = "TESSERA-EXECUTION-CANDIDATE-BINDING-0.1"
_REQUIRED_ENVELOPE_FIELDS = {
    "execution_id", "project_id", "revision_id", "revision_fingerprint",
    "integrity_sha256",
}


def canonical_json(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )


def canonical_sha256(value: Any) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _valid_envelope(envelope: Any) -> bool:
    return verify_execution_envelope(envelope)


def create_execution_candidate_binding(
    envelope: Mapping[str, Any], manifest_lifecycle: Any
) -> dict:
    """Create a hash-bound receipt only for a valid envelope and BOUND manifest."""
    if not _valid_envelope(envelope):
        raise ValueError("Execution envelope is missing, malformed, or tampered")

    recorded = manifest_lifecycle.recorded_manifest(envelope["execution_id"])
    if recorded.get("status") != "BOUND":
        raise ValueError("Candidate provenance is UNKNOWN; binding receipt cannot be created")

    manifest = recorded.get("manifest")
    if not isinstance(manifest, Mapping):
        raise ValueError("Recorded candidate manifest is unavailable")
    expected = {
        "project_id": envelope["project_id"],
        "revision_id": envelope["revision_id"],
        "revision_fingerprint": envelope["revision_fingerprint"],
    }
    mismatches = [
        field for field, value in expected.items() if manifest.get(field) != value
    ]
    if mismatches:
        raise ValueError(
            "Execution envelope and CandidateManifest disagree: "
            + ", ".join(mismatches)
        )

    payload = {
        "schema": SCHEMA_ID,
        "execution_id": envelope["execution_id"],
        "execution_envelope_sha256": envelope["integrity_sha256"],
        "project_id": envelope["project_id"],
        "revision_id": envelope["revision_id"],
        "revision_fingerprint": envelope["revision_fingerprint"],
        "candidate_manifest_sha256": recorded["manifest_sha256"],
    }
    return {**payload, "binding_sha256": canonical_sha256(payload)}


def verify_execution_candidate_binding(
    binding: Mapping[str, Any], envelope: Mapping[str, Any],
    manifest_lifecycle: Any,
) -> dict:
    expected_fields = {
        "schema", "execution_id", "execution_envelope_sha256", "project_id",
        "revision_id", "revision_fingerprint", "candidate_manifest_sha256",
        "binding_sha256",
    }
    """Fail closed unless receipt, envelope, and immutable manifest all agree."""
    if not isinstance(binding, Mapping) or not _valid_envelope(envelope):
        return {"status": "UNKNOWN", "reason": "ENVELOPE_INVALID_OR_UNVERIFIABLE"}
    supplied = dict(binding)
    if set(supplied) != expected_fields:
        return {"status": "UNKNOWN", "reason": "BINDING_RECEIPT_FIELDS_INVALID"}
    digest = supplied.pop("binding_sha256", None)
    if (
        supplied.get("schema") != SCHEMA_ID
        or not isinstance(digest, str)
        or canonical_sha256(supplied) != digest
    ):
        return {"status": "UNKNOWN", "reason": "BINDING_RECEIPT_INVALID"}
    expected = {
        "execution_id": envelope.get("execution_id"),
        "execution_envelope_sha256": envelope.get("integrity_sha256"),
        "project_id": envelope.get("project_id"),
        "revision_id": envelope.get("revision_id"),
        "revision_fingerprint": envelope.get("revision_fingerprint"),
    }
    if any(supplied.get(key) != value for key, value in expected.items()):
        return {"status": "UNKNOWN", "reason": "ENVELOPE_BINDING_MISMATCH"}

    recorded = manifest_lifecycle.recorded_manifest(envelope["execution_id"])
    if recorded.get("status") != "BOUND":
        return {"status": "UNKNOWN", "reason": recorded.get("reason", "MANIFEST_NOT_BOUND")}
    if supplied.get("candidate_manifest_sha256") != recorded.get("manifest_sha256"):
        return {"status": "UNKNOWN", "reason": "MANIFEST_HASH_MISMATCH"}
    manifest = recorded.get("manifest")
    if not isinstance(manifest, Mapping) or any(
        manifest.get(key) != expected[key]
        for key in ("project_id", "revision_id", "revision_fingerprint")
    ):
        return {"status": "UNKNOWN", "reason": "EXECUTION_REVISION_BINDING_MISMATCH"}
    return {
        "status": "BOUND",
        "reason": "ENVELOPE_AND_CANDIDATE_MANIFEST_MATCH",
        "execution_envelope_sha256": envelope["integrity_sha256"],
        "candidate_manifest_sha256": recorded["manifest_sha256"],
    }
