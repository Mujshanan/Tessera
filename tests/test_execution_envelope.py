import json
import sqlite3
from pathlib import Path

import pytest

from tessera_core.execution_envelope import (
    SCHEMA_ID,
    canonical_sha256,
    create_execution_envelope,
    verify_execution_envelope,
)
from tessera_core.versioning import ProjectVersionStore


def envelope_fields(**overrides):
    fields = {
        "schema": SCHEMA_ID,
        "execution_id": "EXEC-1",
        "project_id": "PROJECT-1",
        "revision_id": "REV-1",
        "revision_fingerprint": "1" * 64,
        "graph_id": "GRAPH-1",
        "graph_fingerprint": "2" * 64,
        "node_implementations": [
            {
                "node_id": "solve",
                "type_id": "structural.solve",
                "type_version": "1.0.0",
                "implementation_ref": "tessera.structural:solve@1.0.0",
            },
            {
                "node_id": "model",
                "type_id": "structural.model",
                "type_version": "1.0.0",
                "implementation_ref": "tessera.structural:model@1.0.0",
            },
        ],
        "input_hash": "3" * 64,
        "output_hash": "4" * 64,
        "environment": {
            "runtime": "CPython 3.12",
            "platform": "linux-x86_64",
            "dependency_lock_sha256": "5" * 64,
        },
        "started_at": "2026-12-15T08:00:00+00:00",
        "completed_at": "2026-12-15T08:00:01+00:00",
        "execution_status": "SUCCEEDED",
        "cal_verdict": "PASS",
        "cal_evidence_refs": ["CAL-EVIDENCE-1"],
    }
    fields.update(overrides)
    return fields


def test_execution_envelope_is_canonical_and_hash_bound():
    fields = envelope_fields(node_implementations=list(reversed(envelope_fields()["node_implementations"])))
    first = create_execution_envelope(**fields)
    second = create_execution_envelope(**envelope_fields())
    assert first == second
    assert verify_execution_envelope(first)
    assert first["integrity_sha256"] == canonical_sha256(
        {key: value for key, value in first.items() if key != "integrity_sha256"}
    )


def test_tampering_invalidates_envelope():
    envelope = create_execution_envelope(**envelope_fields())
    envelope["environment"]["runtime"] = "modified runtime"
    assert not verify_execution_envelope(envelope)


def test_unknown_fields_and_bad_hashes_fail_closed():
    fields = envelope_fields(unreviewed=True)
    with pytest.raises(ValueError, match="unknown fields"):
        create_execution_envelope(**fields)
    with pytest.raises(ValueError, match="SHA-256"):
        create_execution_envelope(**envelope_fields(input_hash="not-a-hash"))


def test_failed_or_abstained_execution_cannot_claim_output_hash_or_cal_pass():
    with pytest.raises(ValueError, match="CAL PASS requires"):
        create_execution_envelope(**envelope_fields(execution_status="FAILED"))
    with pytest.raises(ValueError, match="must not declare output_hash"):
        create_execution_envelope(**envelope_fields(
            execution_status="FAILED", cal_verdict="FAIL"
        ))
    failed = create_execution_envelope(**envelope_fields(
        execution_status="FAILED", cal_verdict="ABSTAIN", output_hash=None,
        cal_evidence_refs=[],
    ))
    assert verify_execution_envelope(failed)


def test_invalid_timestamp_order_and_timezone_are_rejected():
    with pytest.raises(ValueError, match="timezone"):
        create_execution_envelope(**envelope_fields(started_at="2026-12-15T08:00:00"))
    with pytest.raises(ValueError, match="precede"):
        create_execution_envelope(**envelope_fields(
            started_at="2026-12-15T08:00:02+00:00",
            completed_at="2026-12-15T08:00:01+00:00",
        ))


def test_store_attaches_one_envelope_to_existing_execution_and_checks_binding():
    store = ProjectVersionStore()
    revision = store.create_project("PROJECT-1", {"objects": {}})
    execution_id = store.record_execution(
        project_id="PROJECT-1", revision_id=revision, run_id="RUN-1",
        model_fingerprint="model", solver_fingerprint="solver",
        rules_fingerprint="rules", result_fingerprint="result",
    )
    fields = envelope_fields(
        execution_id=execution_id,
        revision_id=revision,
        revision_fingerprint=store.get_revision(revision)["snapshot_fingerprint"],
    )
    envelope = create_execution_envelope(**fields)
    assert store.attach_execution_envelope(execution_id, envelope) == envelope["integrity_sha256"]
    assert store.get_execution_envelope(execution_id) == envelope
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        store.attach_execution_envelope(execution_id, envelope)

    tampered = dict(envelope)
    tampered["project_id"] = "OTHER-PROJECT"
    tampered = create_execution_envelope(**{
        key: value for key, value in tampered.items() if key != "integrity_sha256"
    })
    with pytest.raises(ValueError, match="project_id"):
        store.attach_execution_envelope(execution_id, tampered)


def test_envelope_rows_are_immutable():
    store = ProjectVersionStore()
    revision = store.create_project("PROJECT-1", {"objects": {}})
    execution_id = store.record_execution(
        project_id="PROJECT-1", revision_id=revision, run_id="RUN-IMMUTABLE",
        model_fingerprint="model", solver_fingerprint="solver",
        rules_fingerprint="rules", result_fingerprint="result",
    )
    envelope = create_execution_envelope(**envelope_fields(
        execution_id=execution_id,
        revision_id=revision,
        revision_fingerprint=store.get_revision(revision)["snapshot_fingerprint"],
    ))
    store.attach_execution_envelope(execution_id, envelope)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "UPDATE execution_envelopes SET envelope_sha256=? WHERE execution_id=?",
            ("0" * 64, execution_id),
        )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "DELETE FROM execution_envelopes WHERE execution_id=?", (execution_id,)
        )


def test_schema_one_database_migrates_without_fabricating_old_envelopes():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript("""
        CREATE TABLE projects(project_id TEXT PRIMARY KEY);
        CREATE TABLE revisions(revision_id TEXT PRIMARY KEY);
        CREATE TABLE executions(
            execution_id TEXT PRIMARY KEY REFERENCES projects(project_id)
        );
        PRAGMA user_version=1;
    """)
    store = ProjectVersionStore(connection=connection)
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert store.db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='execution_envelopes'"
    ).fetchone() is not None
    assert store.db.execute("SELECT COUNT(*) FROM execution_envelopes").fetchone()[0] == 0


def test_json_schema_accepts_created_envelope():
    import jsonschema

    schema_path = Path(__file__).parents[1] / "schemas" / "execution-envelope-0.1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    envelope = create_execution_envelope(**envelope_fields())
    jsonschema.validate(envelope, schema)

def test_json_schema_enforces_execution_and_cal_state_relationships():
    import jsonschema

    schema_path = Path(__file__).parents[1] / "schemas" / "execution-envelope-0.1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    invalid = create_execution_envelope(**envelope_fields())
    invalid["execution_status"] = "FAILED"
    invalid["output_hash"] = None
    invalid["integrity_sha256"] = canonical_sha256({
        key: value for key, value in invalid.items() if key != "integrity_sha256"
    })
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(invalid, schema)
