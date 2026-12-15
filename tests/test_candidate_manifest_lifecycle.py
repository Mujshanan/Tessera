import sqlite3

import pytest

from tessera_core.candidate_manifest import create_candidate_manifest
from tessera_core.candidate_manifest_lifecycle import (
    CandidateManifestBindingError,
    CandidateManifestLifecycle,
)
from tessera_core.versioning import ProjectVersionStore
from tessera_core.execution_envelope import SCHEMA_ID, create_execution_envelope


def _snapshot():
    return {"schema": "TEST-0.1", "objects": {"MEMBER-1": {"area": 0.01}}}


def _manifest(base_project_id, base_revision_id, base_revision_fingerprint, **changes):
    fields = {
        "candidate_id": "TRUSS-ANALYSIS",
        "candidate_version": "0.1.0",
        "project_id": base_project_id,
        "revision_id": base_revision_id,
        "revision_fingerprint": base_revision_fingerprint,
        "design_basis_fingerprint": "1" * 64,
        "input_fingerprint": "2" * 64,
        "dependencies": [{
            "kind": "solver", "identity": "openseespy",
            "version": "3.8.0.0", "sha256": "3" * 64,
        }],
    }
    fields.update(changes)
    return create_candidate_manifest(**fields)


def _execution(store, project_id, revision_id, run_id="RUN-1"):
    execution_id = store.record_execution(
        project_id=project_id,
        revision_id=revision_id,
        run_id=run_id,
        model_fingerprint="a" * 64,
        solver_fingerprint="b" * 64,
        rules_fingerprint="c" * 64,
        result_fingerprint="d" * 64,
    )
    revision = store.get_revision(revision_id)
    envelope = create_execution_envelope(
        schema=SCHEMA_ID,
        execution_id=execution_id,
        project_id=project_id,
        revision_id=revision_id,
        revision_fingerprint=revision["snapshot_fingerprint"],
        graph_id="TEST-GRAPH",
        graph_fingerprint="1" * 64,
        node_implementations=[{
            "node_id": "solve",
            "type_id": "structural.solve",
            "type_version": "1",
            "implementation_ref": "test-solver@1",
        }],
        input_hash="2" * 64,
        output_hash="3" * 64,
        environment={"runtime": "CPython test", "platform": "test"},
        started_at="2026-12-15T08:00:00+00:00",
        completed_at="2026-12-15T08:00:01+00:00",
        execution_status="SUCCEEDED",
        cal_verdict="ABSTAIN",
        cal_evidence_refs=[],
    )
    store.attach_execution_envelope(execution_id, envelope)
    return execution_id


def test_manifest_is_bound_by_hash_to_exact_execution_revision():
    store = ProjectVersionStore()
    revision = store.create_project("P1", _snapshot())
    revision_data = store.get_revision(revision)
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)
    manifest = _manifest("P1", revision, revision_data["snapshot_fingerprint"])

    digest = lifecycle.bind_execution(execution_id, manifest)
    recorded = lifecycle.recorded_manifest(execution_id)

    assert digest == manifest["manifest_sha256"]
    assert recorded["status"] == "BOUND"
    assert recorded["manifest_sha256"] == digest
    assert recorded["manifest"] == manifest


def test_legacy_execution_without_manifest_is_unknown_not_reusable():
    store = ProjectVersionStore()
    revision = store.create_project("P1", _snapshot())
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)

    assert lifecycle.recorded_manifest(execution_id) == {
        "status": "UNKNOWN", "reason": "MANIFEST_BINDING_MISSING"
    }
    assert lifecycle.evaluate_reuse(execution_id, None)["status"] == "UNKNOWN"


@pytest.mark.parametrize("field,value", [
    ("project_id", "OTHER"),
    ("revision_id", "OTHER-REVISION"),
    ("revision_fingerprint", "f" * 64),
])
def test_manifest_cannot_be_bound_to_wrong_project_or_revision(field, value):
    store = ProjectVersionStore()
    revision = store.create_project("P1", _snapshot())
    revision_data = store.get_revision(revision)
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)
    manifest = _manifest(
        "P1", revision, revision_data["snapshot_fingerprint"],
        **{field: value},
    )

    with pytest.raises(CandidateManifestBindingError):
        lifecycle.bind_execution(execution_id, manifest)
    assert lifecycle.recorded_manifest(execution_id)["status"] == "UNKNOWN"


def test_execution_manifest_binding_is_immutable_and_idempotent_for_same_hash():
    store = ProjectVersionStore()
    revision = store.create_project("P1", _snapshot())
    revision_data = store.get_revision(revision)
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)
    manifest = _manifest("P1", revision, revision_data["snapshot_fingerprint"])

    digest = lifecycle.bind_execution(execution_id, manifest)
    assert lifecycle.bind_execution(execution_id, manifest) == digest
    with pytest.raises(CandidateManifestBindingError):
        lifecycle.bind_execution(
            execution_id,
            _manifest(
                "P1", revision, revision_data["snapshot_fingerprint"],
                input_fingerprint="4" * 64,
            ),
        )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "DELETE FROM execution_candidate_manifests WHERE execution_id=?",
            (execution_id,),
        )


def test_exact_candidate_is_valid_and_corrected_revision_is_stale():
    store = ProjectVersionStore()
    revision = store.create_project("P1", _snapshot())
    revision_data = store.get_revision(revision)
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)
    original = _manifest("P1", revision, revision_data["snapshot_fingerprint"])
    lifecycle.bind_execution(execution_id, original)

    assert lifecycle.evaluate_reuse(execution_id, original)["status"] == "VALID"
    corrected = _manifest(
        "P1", "REVISION-2", "e" * 64, input_fingerprint="5" * 64
    )
    decision = lifecycle.evaluate_reuse(execution_id, corrected)
    assert decision["status"] == "STALE"
    assert "revision_id" in decision["changed_fields"]
    assert "input_fingerprint" in decision["changed_fields"]


def test_invalid_current_manifest_produces_unknown():
    store = ProjectVersionStore()
    revision = store.create_project("P1", _snapshot())
    revision_data = store.get_revision(revision)
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)
    original = _manifest("P1", revision, revision_data["snapshot_fingerprint"])
    lifecycle.bind_execution(execution_id, original)

    tampered = dict(original)
    tampered["input_fingerprint"] = "9" * 64
    assert lifecycle.evaluate_reuse(execution_id, tampered)["status"] == "UNKNOWN"


def test_schema_is_additive_and_reopening_keeps_immutable_binding():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    store = ProjectVersionStore(connection=connection)
    revision = store.create_project("P1", _snapshot())
    revision_data = store.get_revision(revision)
    execution_id = _execution(store, "P1", revision)
    lifecycle = CandidateManifestLifecycle(store.db)
    manifest = _manifest("P1", revision, revision_data["snapshot_fingerprint"])
    lifecycle.bind_execution(execution_id, manifest)

    # Re-initialization is the migration/reopen path; it must be idempotent.
    reopened = CandidateManifestLifecycle(store.db)
    assert reopened.recorded_manifest(execution_id)["status"] == "BOUND"
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == 2


def test_schema_v1_migrates_without_fabricating_execution_envelopes():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript("""
        CREATE TABLE revisions(revision_id TEXT PRIMARY KEY);
        CREATE TABLE executions(execution_id TEXT PRIMARY KEY);
        PRAGMA user_version=1;
    """)
    store = ProjectVersionStore(connection=connection)
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert store.db.execute(
        "SELECT COUNT(*) FROM execution_envelopes"
    ).fetchone()[0] == 0
