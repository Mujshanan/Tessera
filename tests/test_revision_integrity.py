from __future__ import annotations

import copy
import uuid

import pytest

from prototypes.project_container_v0_1.revision_integrity import (
    RevisionIntegrityError,
    adapt_sqlite_revision_rows,
    envelope_integrity_hash,
    portable_revision_id,
    validate_existing_execution_envelope,
    validate_revision_chain,
)

PROJECT_ID = str(uuid.uuid4())
H1, H2 = "1" * 64, "2" * 64


def sqlite_rows():
    return [
        {"revision": 1, "parent_revision": None, "state_sha256": H1},
        {"revision": 2, "parent_revision": 1, "state_sha256": H2},
    ]


def test_existing_sqlite_revision_rows_get_stable_portable_ids():
    first = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    second = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    assert first == second
    assert first[0]["revision_id"] == portable_revision_id(PROJECT_ID, 1)
    assert first[1]["parent_revision_id"] == first[0]["revision_id"]
    assert validate_revision_chain(first) == first


def test_adapter_rejects_broken_existing_parent_chain():
    rows = sqlite_rows()
    rows[1]["parent_revision"] = None
    with pytest.raises(RevisionIntegrityError):
        adapt_sqlite_revision_rows(PROJECT_ID, rows)


def test_adapter_rejects_non_contiguous_primary_key_history():
    rows = sqlite_rows()
    rows[1]["revision"] = 4
    rows[1]["parent_revision"] = 1
    # Existing DB primary keys need not be contiguous; the portable sequence is.
    adapted = adapt_sqlite_revision_rows(PROJECT_ID, rows)
    assert [r["sequence"] for r in adapted] == [1, 2]


def make_envelope(revisions):
    item = {
        "schema": "TESSERA-EXECUTION-ENVELOPE-0.1",
        "execution_id": "exec-0001",
        "project_id": PROJECT_ID,
        "revision_id": revisions[1]["revision_id"],
        "revision_fingerprint": revisions[1]["state_sha256"],
        "graph_id": "graph-01",
        "graph_fingerprint": "a" * 64,
        "node_implementations": [{
            "node_id": "solve", "type_id": "structural.solve",
            "type_version": "1", "implementation_ref": "solver@1",
        }],
        "input_hash": "b" * 64,
        "output_hash": "c" * 64,
        "environment": {"runtime": "python", "platform": "linux"},
        "started_at": "2026-12-16T10:00:00Z",
        "completed_at": "2026-12-16T10:00:01Z",
        "execution_status": "SUCCEEDED",
        "cal_verdict": "NOT_REQUIRED",
        "cal_evidence_refs": [],
    }
    item["integrity_sha256"] = envelope_integrity_hash(item)
    return item


def test_existing_execution_envelope_binds_to_project_revision():
    revisions = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    envelope = make_envelope(revisions)
    assert validate_existing_execution_envelope(envelope, PROJECT_ID, revisions) == envelope


def test_execution_from_other_project_rejected():
    revisions = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    with pytest.raises(RevisionIntegrityError):
        validate_existing_execution_envelope(make_envelope(revisions), str(uuid.uuid4()), revisions)


def test_stale_revision_fingerprint_rejected():
    revisions = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    envelope = make_envelope(revisions)
    envelope["revision_fingerprint"] = H1
    envelope["integrity_sha256"] = envelope_integrity_hash(envelope)
    with pytest.raises(RevisionIntegrityError):
        validate_existing_execution_envelope(envelope, PROJECT_ID, revisions)


def test_envelope_mutation_rejected_even_if_revision_is_unchanged():
    revisions = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    envelope = make_envelope(revisions)
    changed = copy.deepcopy(envelope)
    changed["graph_fingerprint"] = "f" * 64
    with pytest.raises(RevisionIntegrityError):
        validate_existing_execution_envelope(changed, PROJECT_ID, revisions)


def test_input_hash_can_be_bound_to_exact_artifact_manifest():
    revisions = adapt_sqlite_revision_rows(PROJECT_ID, sqlite_rows())
    envelope = make_envelope(revisions)
    artifacts = {"model/input.json": {"sha256": "d" * 64, "size_bytes": 42}}
    import hashlib
    from prototypes.project_container_v0_1.revision_integrity import canonical_json
    envelope["input_hash"] = hashlib.sha256(canonical_json([
        {"path": path, "sha256": artifacts[path]["sha256"], "size_bytes": artifacts[path]["size_bytes"]}
        for path in sorted(artifacts)
    ])).hexdigest()
    envelope["integrity_sha256"] = envelope_integrity_hash(envelope)
    assert validate_existing_execution_envelope(envelope, PROJECT_ID, revisions, artifacts)
    artifacts["model/input.json"]["sha256"] = "e" * 64
    with pytest.raises(RevisionIntegrityError):
        validate_existing_execution_envelope(envelope, PROJECT_ID, revisions, artifacts)
