"""T02 adapters and validators for the existing Tessera revision/envelope model.

This does not create a second revision store. It derives portable identifiers
from the existing SQLite revision primary keys and validates existing v0.1
execution envelopes against that revision history.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

_REVISION_DOMAIN = b"TESSERA:REVISION:0.1\\x00"
_ENVELOPE_DOMAIN = b"TESSERA:EXECUTION-ENVELOPE:0.1\\x00"
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_REVISION_KEYS = {"revision_id", "sequence", "parent_revision_id", "state_sha256", "previous_revision_sha256", "revision_sha256"}


class RevisionIntegrityError(ValueError):
    """Raised when revision history or an execution binding is inconsistent."""


def canonical_json(value: Any) -> bytes:
    """The existing v0.1 sorted-key compact UTF-8 profile; not RFC 8785."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise RevisionIntegrityError(f"{field} must be lowercase SHA-256 hex")
    return value


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise RevisionIntegrityError(f"{field} must be a canonical UUID")
    try:
        parsed = uuid.UUID(value)
    except ValueError as exc:
        raise RevisionIntegrityError(f"{field} must be a canonical UUID") from exc
    if str(parsed) != value:
        raise RevisionIntegrityError(f"{field} must be a canonical lowercase UUID")
    return value


def portable_revision_id(project_id: str, database_revision: int) -> str:
    """Stable UUIDv5 adapter for an existing SQLite revision primary key."""
    _uuid(project_id, "project_id")
    if type(database_revision) is not int or database_revision < 1:
        raise RevisionIntegrityError("database revision must be a positive integer")
    return str(uuid.uuid5(uuid.UUID(project_id), f"tessera-sqlite-revision:{database_revision}"))


def revision_hash(record: Mapping[str, Any]) -> str:
    payload = {key: record[key] for key in ("revision_id", "sequence", "parent_revision_id", "state_sha256", "previous_revision_sha256")}
    return hashlib.sha256(_REVISION_DOMAIN + canonical_json(payload)).hexdigest()


def build_revision_record(*, revision_id: str, sequence: int, parent_revision_id: str | None, state_sha256: str, previous_revision_sha256: str | None) -> dict[str, Any]:
    record = {"revision_id": revision_id, "sequence": sequence, "parent_revision_id": parent_revision_id, "state_sha256": state_sha256, "previous_revision_sha256": previous_revision_sha256}
    record["revision_sha256"] = revision_hash(record)
    return record


def adapt_sqlite_revision_rows(project_id: str, rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Map existing revisions (revision,parent_revision,state_sha256) to portable records."""
    _uuid(project_id, "project_id")
    ordered = sorted((dict(row) for row in rows), key=lambda row: row["revision"])
    result: list[dict[str, Any]] = []
    previous_hash: str | None = None
    previous_database_id: int | None = None
    for sequence, row in enumerate(ordered, start=1):
        database_id = row["revision"]
        if type(database_id) is not int or database_id < 1:
            raise RevisionIntegrityError("SQLite revision primary key must be a positive integer")
        expected_parent = previous_database_id
        if row.get("parent_revision") != expected_parent:
            raise RevisionIntegrityError("existing revision parent chain is not linear/contiguous")
        record = build_revision_record(
            revision_id=portable_revision_id(project_id, database_id),
            sequence=sequence,
            parent_revision_id=portable_revision_id(project_id, expected_parent) if expected_parent is not None else None,
            state_sha256=row["state_sha256"],
            previous_revision_sha256=previous_hash,
        )
        result.append(record)
        previous_hash = record["revision_sha256"]
        previous_database_id = database_id
    return result


def validate_revision_chain(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if not records:
        raise RevisionIntegrityError("revision chain must not be empty")
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    previous_id: str | None = None
    previous_hash: str | None = None
    for sequence, raw in enumerate(records, start=1):
        if not isinstance(raw, Mapping) or set(raw) != _REVISION_KEYS:
            raise RevisionIntegrityError(f"revision {sequence} has missing or unknown fields")
        record = dict(raw)
        _uuid(record["revision_id"], "revision_id")
        if record["parent_revision_id"] is not None:
            _uuid(record["parent_revision_id"], "parent_revision_id")
        if record["revision_id"] in seen:
            raise RevisionIntegrityError("duplicate revision_id in chain")
        seen.add(record["revision_id"])
        if type(record["sequence"]) is not int or record["sequence"] != sequence:
            raise RevisionIntegrityError("revision sequence must be contiguous and start at 1")
        if record["parent_revision_id"] != previous_id:
            raise RevisionIntegrityError("revision parent does not match preceding revision")
        if record["previous_revision_sha256"] != previous_hash:
            raise RevisionIntegrityError("revision hash-chain link is broken")
        _digest(record["state_sha256"], "state_sha256")
        if previous_hash is not None:
            _digest(record["previous_revision_sha256"], "previous_revision_sha256")
        expected = revision_hash(record)
        if _digest(record["revision_sha256"], "revision_sha256") != expected:
            raise RevisionIntegrityError("revision record hash mismatch")
        validated.append(record)
        previous_id, previous_hash = record["revision_id"], expected
    return validated


def envelope_integrity_hash(envelope: Mapping[str, Any]) -> str:
    payload = {key: value for key, value in envelope.items() if key != "integrity_sha256"}
    return hashlib.sha256(_ENVELOPE_DOMAIN + canonical_json(payload)).hexdigest()


def validate_existing_execution_envelope(envelope: Mapping[str, Any], project_id: str, revisions: Sequence[Mapping[str, Any]], artifact_index: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Validate the repository's existing EXECUTION-ENVELOPE-0.1 shape.

    The schema remains authoritative for graph/node/runtime fields. This
    validator adds project/revision binding and optional artifact-set binding.
    """
    if not isinstance(envelope, Mapping):
        raise RevisionIntegrityError("execution envelope must be an object")
    item = dict(envelope)
    if item.get("schema") != "TESSERA-EXECUTION-ENVELOPE-0.1":
        raise RevisionIntegrityError("unsupported execution envelope schema")
    _uuid(project_id, "project_id")
    if item.get("project_id") != project_id:
        raise RevisionIntegrityError("execution belongs to a different project")
    chain = validate_revision_chain(revisions)
    matches = [r for r in chain if r["revision_id"] == item.get("revision_id")]
    if len(matches) != 1:
        raise RevisionIntegrityError("execution references an unknown revision")
    revision = matches[0]
    if item.get("revision_fingerprint") != revision["state_sha256"]:
        raise RevisionIntegrityError("execution revision fingerprint is stale or mismatched")
    _digest(item.get("revision_fingerprint"), "revision_fingerprint")
    _digest(item.get("integrity_sha256"), "integrity_sha256")
    if envelope_integrity_hash(item) != item["integrity_sha256"]:
        raise RevisionIntegrityError("execution envelope integrity hash mismatch")
    if artifact_index is not None:
        # The existing v0.1 envelope exposes a single input_hash. Bind it to
        # the exact sorted artifact manifest supplied by the project adapter.
        expected_input_hash = hashlib.sha256(canonical_json([
            {"path": path, "sha256": artifact_index[path]["sha256"], "size_bytes": artifact_index[path]["size_bytes"]}
            for path in sorted(artifact_index)
        ])).hexdigest()
        if item.get("input_hash") != expected_input_hash:
            raise RevisionIntegrityError("execution input hash does not match revision artifact manifest")
    return item
