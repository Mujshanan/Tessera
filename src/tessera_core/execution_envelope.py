"""Canonical, hash-bound execution envelopes for Tessera.

The envelope records what ran and what assurance outcome was returned. It does
not represent engineer approval, construction release, or a digital signature.
"""
from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import json
import re
from typing import Any, Mapping


SCHEMA_ID = "TESSERA-EXECUTION-ENVELOPE-0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_EXECUTION_STATES = {"SUCCEEDED", "FAILED", "ABSTAINED"}
_CAL_VERDICTS = {"NOT_REQUIRED", "PASS", "FAIL", "ABSTAIN"}
_REQUIRED = {
    "schema", "execution_id", "project_id", "revision_id",
    "revision_fingerprint", "graph_id", "graph_fingerprint",
    "node_implementations", "input_hash", "output_hash", "environment",
    "started_at", "completed_at", "execution_status", "cal_verdict",
    "cal_evidence_refs",
}


def canonical_json(value: Any) -> str:
    """Serialize JSON deterministically; reject NaN and unsupported values."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )


def canonical_sha256(value: Any) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _nonempty(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")


def _digest(value: Any, field: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")


def _timestamp(value: Any, field: str) -> datetime:
    _nonempty(value, field)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed


def validate_execution_envelope(envelope: Mapping[str, Any]) -> dict:
    """Validate and return a detached JSON-compatible canonical envelope."""
    if not isinstance(envelope, Mapping):
        raise TypeError("execution envelope must be a mapping")
    data = dict(envelope)
    missing = _REQUIRED - set(data)
    unknown = set(data) - _REQUIRED
    if missing:
        raise ValueError(f"execution envelope missing fields: {sorted(missing)}")
    if unknown:
        raise ValueError(f"execution envelope has unknown fields: {sorted(unknown)}")
    if data["schema"] != SCHEMA_ID:
        raise ValueError(f"unsupported execution envelope schema: {data['schema']!r}")

    for field in ("execution_id", "project_id", "revision_id", "graph_id"):
        _nonempty(data[field], field)
    for field in ("revision_fingerprint", "graph_fingerprint", "input_hash"):
        _digest(data[field], field)
    if data["output_hash"] is not None:
        _digest(data["output_hash"], "output_hash")

    implementations = data["node_implementations"]
    if not isinstance(implementations, list) or not implementations:
        raise ValueError("node_implementations must be a non-empty list")
    normalized = []
    seen = set()
    for item in implementations:
        if not isinstance(item, Mapping):
            raise TypeError("each node implementation must be a mapping")
        item = dict(item)
        expected = {"node_id", "type_id", "type_version", "implementation_ref"}
        if set(item) != expected:
            raise ValueError("node implementation fields must be exactly " + str(sorted(expected)))
        for field in expected:
            _nonempty(item[field], f"node_implementations.{field}")
        if item["node_id"] in seen:
            raise ValueError(f"duplicate node implementation: {item['node_id']}")
        seen.add(item["node_id"])
        normalized.append(item)
    data["node_implementations"] = sorted(normalized, key=lambda item: item["node_id"])

    environment = data["environment"]
    if not isinstance(environment, Mapping):
        raise TypeError("environment must be a mapping")
    environment = dict(environment)
    allowed_environment = {
        "runtime", "platform", "dependency_lock_sha256", "container_image_digest"
    }
    if not {"runtime", "platform"} <= set(environment) or set(environment) - allowed_environment:
        raise ValueError("environment requires runtime/platform and only supported fields")
    _nonempty(environment["runtime"], "environment.runtime")
    _nonempty(environment["platform"], "environment.platform")
    if environment.get("dependency_lock_sha256") is not None:
        _digest(environment["dependency_lock_sha256"], "environment.dependency_lock_sha256")
    if environment.get("container_image_digest") is not None:
        _nonempty(environment["container_image_digest"], "environment.container_image_digest")
    data["environment"] = environment

    started = _timestamp(data["started_at"], "started_at")
    completed = _timestamp(data["completed_at"], "completed_at")
    if completed < started:
        raise ValueError("completed_at cannot precede started_at")

    if data["execution_status"] not in _EXECUTION_STATES:
        raise ValueError("execution_status must be SUCCEEDED, FAILED, or ABSTAINED")
    if data["cal_verdict"] not in _CAL_VERDICTS:
        raise ValueError("cal_verdict must be NOT_REQUIRED, PASS, FAIL, or ABSTAIN")
    if data["cal_verdict"] == "PASS" and data["execution_status"] != "SUCCEEDED":
        raise ValueError("CAL PASS requires successful execution")
    if data["execution_status"] != "SUCCEEDED" and data["output_hash"] is not None:
        raise ValueError("failed or abstained execution must not declare output_hash")

    refs = data["cal_evidence_refs"]
    if not isinstance(refs, list) or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
        raise ValueError("cal_evidence_refs must be a list of non-empty strings")
    if len(set(refs)) != len(refs):
        raise ValueError("cal_evidence_refs must be unique")
    if data["cal_verdict"] == "NOT_REQUIRED" and refs:
        raise ValueError("NOT_REQUIRED CAL verdict cannot carry CAL evidence references")

    # Ensure the complete payload is strict JSON before it is hashed/stored.
    canonical_json(data)
    return data


def create_execution_envelope(**fields: Any) -> dict:
    """Validate fields and append the immutable envelope integrity digest."""
    payload = validate_execution_envelope(fields)
    return {**payload, "integrity_sha256": canonical_sha256(payload)}


def verify_execution_envelope(envelope: Mapping[str, Any]) -> bool:
    """Return False for malformed or tampered envelopes; never repair them."""
    if not isinstance(envelope, Mapping) or "integrity_sha256" not in envelope:
        return False
    supplied = dict(envelope)
    integrity = supplied.pop("integrity_sha256")
    try:
        payload = validate_execution_envelope(supplied)
        return isinstance(integrity, str) and canonical_sha256(payload) == integrity
    except (TypeError, ValueError):
        return False
