import sqlite3

import pytest

from tessera_core.versioning import (
    ConcurrentUpdateError, ProjectVersionStore, snapshot_fingerprint,
)


def initial_snapshot():
    return {
        "schema": "TESSERA-PROJECT-0.1",
        "objects": {
            "COL-01": {"type": "COLUMN", "width_mm": 300, "depth_mm": 300},
            "BEAM-01": {"type": "BEAM", "width_mm": 250, "depth_mm": 450},
        },
    }


def test_project_revision_is_immutable_and_branch_commit_is_recoverable():
    store = ProjectVersionStore()
    r1 = store.create_project("P1", initial_snapshot())
    store.create_branch("P1", "alternative-a", from_revision_id=r1)

    changed = initial_snapshot()
    changed["objects"]["COL-01"]["width_mm"] = 350
    r2 = store.commit_snapshot(
        "P1", changed, expected_head_revision_id=r1,
        message="Increase column width",
    )
    assert r2 != r1
    assert store.get_revision(r1)["snapshot"]["objects"]["COL-01"]["width_mm"] == 300
    assert store.branch_head("P1")["revision_id"] == r2
    assert store.branch_head("P1", "alternative-a")["revision_id"] == r1

    diff = store.compare_revisions(r1, r2)
    assert diff["modified"][0]["object_id"] == "COL-01"
    assert diff["modified"][0]["changes"][0]["path"] == "width_mm"

    restored = store.restore_revision(
        "P1", r1, expected_head_revision_id=r2,
    )
    assert restored not in {r1, r2}
    assert store.get_revision(restored)["snapshot"] == initial_snapshot()
    assert store.get_revision(restored)["parent_revision_id"] == r2


def test_optimistic_concurrency_rejects_stale_writer():
    store = ProjectVersionStore()
    r1 = store.create_project("P1", initial_snapshot())
    first = initial_snapshot()
    first["objects"]["COL-01"]["width_mm"] = 320
    store.commit_snapshot("P1", first, expected_head_revision_id=r1)
    second = initial_snapshot()
    second["objects"]["COL-01"]["width_mm"] = 340
    with pytest.raises(ConcurrentUpdateError):
        store.commit_snapshot("P1", second, expected_head_revision_id=r1)


def test_identical_snapshot_is_noop_and_fingerprint_is_order_independent():
    store = ProjectVersionStore()
    snapshot = initial_snapshot()
    r1 = store.create_project("P1", snapshot)
    assert store.commit_snapshot(
        "P1", snapshot, expected_head_revision_id=r1
    ) == r1
    assert snapshot_fingerprint({"a": 1, "b": 2}) == snapshot_fingerprint(
        {"b": 2, "a": 1}
    )


def test_execution_and_evidence_are_bound_to_exact_revision_and_become_stale():
    store = ProjectVersionStore()
    r1 = store.create_project("P1", initial_snapshot())
    execution = store.record_execution(
        project_id="P1", revision_id=r1, run_id="RUN-1",
        model_fingerprint="model-sha", solver_fingerprint="solver-sha",
        rules_fingerprint="rules-sha", result_fingerprint="result-sha",
    )
    store.attach_evidence(execution, "EV-1", "evidence-sha")
    assert store.execution_status(execution)["status"] == "CURRENT"
    assert store.execution_status(execution)["evidence"][0]["evidence_id"] == "EV-1"

    changed = initial_snapshot()
    changed["objects"]["COL-01"]["width_mm"] = 400
    store.commit_snapshot("P1", changed, expected_head_revision_id=r1)
    status = store.execution_status(execution)
    assert status["status"] == "STALE"
    assert status["reason"] == "BRANCH_HEAD_MOVED"


def test_revisions_cannot_be_updated_or_deleted():
    store = ProjectVersionStore()
    revision = store.create_project("P1", initial_snapshot())
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "UPDATE revisions SET message='tampered' WHERE revision_id=?",
            (revision,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute("DELETE FROM revisions WHERE revision_id=?", (revision,))


def test_branch_cannot_point_to_another_projects_revision():
    store = ProjectVersionStore()
    r1 = store.create_project("P1", initial_snapshot())
    store.create_project("P2", initial_snapshot())
    with pytest.raises(ValueError, match="same project"):
        store.create_branch("P2", "foreign", from_revision_id=r1)



def test_file_backed_store_survives_reopen_and_preserves_branch_history(tmp_path):
    database = tmp_path / "tessera-project.sqlite"
    store = ProjectVersionStore(str(database))
    r1 = store.create_project("P1", initial_snapshot())
    changed = initial_snapshot()
    changed["objects"]["BEAM-01"]["depth_mm"] = 500
    r2 = store.commit_snapshot("P1", changed, expected_head_revision_id=r1)
    store.close()

    reopened = ProjectVersionStore(str(database))
    assert reopened.branch_head("P1")["revision_id"] == r2
    history = reopened.history("P1")
    assert [item["revision_id"] for item in history] == [r2, r1]
    assert reopened.get_revision(r1)["snapshot"] == initial_snapshot()
    reopened.close()


def test_snapshot_rejects_non_mapping_object_collection_and_invalid_ids():
    store = ProjectVersionStore()
    with pytest.raises(TypeError, match="objects"):
        store.create_project("BAD-1", {"objects": []})
    with pytest.raises(ValueError, match="object IDs"):
        store.create_project("BAD-2", {"objects": {"": {"type": "BEAM"}}})
    with pytest.raises(TypeError, match="mapping"):
        store.create_project("BAD-3", ["not", "a", "snapshot"])


def test_execution_and_evidence_links_are_immutable():
    store = ProjectVersionStore()
    revision = store.create_project("P1", initial_snapshot())
    execution = store.record_execution(
        project_id="P1", revision_id=revision, run_id="RUN-IMMUTABLE",
        model_fingerprint="m", solver_fingerprint="s",
        rules_fingerprint="r", result_fingerprint="o",
    )
    store.attach_evidence(execution, "EV-IMMUTABLE", "e")
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "UPDATE executions SET result_fingerprint='changed' WHERE execution_id=?",
            (execution,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "UPDATE evidence_links SET evidence_fingerprint='changed' WHERE evidence_id=?",
            ("EV-IMMUTABLE",),
        )


def test_evidence_payload_is_persisted_and_retrievable_with_immutable_hash():
    from tessera_core.assurance import create_evidence_record, verify_evidence_record

    store = ProjectVersionStore()
    revision = store.create_project("P-EVIDENCE", initial_snapshot())
    execution = store.record_execution(
        project_id="P-EVIDENCE", revision_id=revision, run_id="RUN-EVIDENCE",
        model_fingerprint="m", solver_fingerprint="s",
        rules_fingerprint="r", result_fingerprint="o",
    )
    record = create_evidence_record(
        project_id="P-EVIDENCE", revision_id=revision, model_fingerprint="m",
        solver_identity={"id": "solver"}, verification={"status": "VERIFICATION_PASSED"},
        run_id="RUN-EVIDENCE",
        context_fingerprints={
            "graph": "a" * 64, "node_contracts": "b" * 64,
            "node_contract_schema": "TESSERA-NODE-CONTRACTS-0.1",
        },
        execution_fingerprints={"solver": "s", "rules": "r", "result": "o"},
    )
    store.attach_evidence(
        execution, "EV-PERSISTED", record["integrity_sha256"], evidence_record=record
    )
    loaded = store.get_execution_evidence(execution)
    assert loaded[0]["record"] == record
    assert verify_evidence_record(loaded[0]["record"])
    assert loaded[0]["evidence_fingerprint"] == record["integrity_sha256"]
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == 2


@pytest.mark.parametrize(
    ("field", "wrong_value"),
    [
        ("project_id", "P-OTHER"),
        ("revision_id", "R-OTHER"),
        ("run_id", "RUN-OTHER"),
        ("model_fingerprint", "MODEL-OTHER"),
    ],
)
def test_evidence_link_rejects_payload_bound_to_another_execution(field, wrong_value):
    from tessera_core.assurance import create_evidence_record

    store = ProjectVersionStore()
    revision = store.create_project("P-BOUND", initial_snapshot())
    execution = store.record_execution(
        project_id="P-BOUND", revision_id=revision, run_id="RUN-BOUND",
        model_fingerprint="MODEL-BOUND", solver_fingerprint="s",
        rules_fingerprint="r", result_fingerprint="o",
    )
    bindings = {
        "project_id": "P-BOUND",
        "revision_id": revision,
        "run_id": "RUN-BOUND",
        "model_fingerprint": "MODEL-BOUND",
    }
    bindings[field] = wrong_value
    record = create_evidence_record(
        **bindings, solver_identity={"id": "solver"},
        verification={"status": "VERIFICATION_PASSED"},
        execution_fingerprints={"solver": "s", "rules": "r", "result": "o"},
    )
    with pytest.raises(ValueError, match=field):
        store.attach_evidence(
            execution, "EV-CROSS-LINK", record["integrity_sha256"],
            evidence_record=record,
        )


def test_evidence_link_rejects_unknown_execution_and_non_mapping_payload():
    store = ProjectVersionStore()
    with pytest.raises(KeyError, match="Unknown execution"):
        store.attach_evidence("missing", "EV-MISSING", "hash")
    revision = store.create_project("P-TYPE", initial_snapshot())
    execution = store.record_execution(
        project_id="P-TYPE", revision_id=revision, run_id="RUN-TYPE",
        model_fingerprint="m", solver_fingerprint="s",
        rules_fingerprint="r", result_fingerprint="o",
    )
    with pytest.raises(TypeError, match="mapping"):
        store.attach_evidence(
            execution, "EV-TYPE", "hash", evidence_record=["not", "a", "mapping"]
        )


@pytest.mark.parametrize(
    ("field", "wrong_value"),
    [("solver", "solver-other"), ("rules", "rules-other"), ("result", "result-other")],
)
def test_evidence_link_rejects_solver_rules_and_result_fingerprint_mismatch(field, wrong_value):
    from tessera_core.assurance import create_evidence_record

    store = ProjectVersionStore()
    revision = store.create_project("P-FP-BOUND", initial_snapshot())
    execution = store.record_execution(
        project_id="P-FP-BOUND", revision_id=revision, run_id="RUN-FP-BOUND",
        model_fingerprint="model", solver_fingerprint="solver",
        rules_fingerprint="rules", result_fingerprint="result",
    )
    fingerprints = {"solver": "solver", "rules": "rules", "result": "result"}
    fingerprints[field] = wrong_value
    record = create_evidence_record(
        project_id="P-FP-BOUND", revision_id=revision, run_id="RUN-FP-BOUND",
        model_fingerprint="model", solver_identity={"id": "solver"},
        verification={"status": "VERIFICATION_PASSED"},
        execution_fingerprints=fingerprints,
    )
    with pytest.raises(ValueError, match=field):
        store.attach_evidence(
            execution, "EV-FP-CROSS-LINK", record["integrity_sha256"],
            evidence_record=record,
        )


def test_evidence_link_rejects_payload_hash_mismatch():
    store = ProjectVersionStore()
    revision = store.create_project("P-EVIDENCE-BAD", initial_snapshot())
    execution = store.record_execution(
        project_id="P-EVIDENCE-BAD", revision_id=revision, run_id="RUN-EVIDENCE-BAD",
        model_fingerprint="m", solver_fingerprint="s",
        rules_fingerprint="r", result_fingerprint="o",
    )
    with pytest.raises(ValueError, match="does not match"):
        store.attach_evidence(
            execution, "EV-BAD", "wrong-hash",
            evidence_record={"integrity_sha256": "different"},
        )


def test_legacy_hash_only_evidence_is_not_misrepresented_as_revalidated():
    from tessera_core.structural_contracts import load_and_classify_execution_evidence

    store = ProjectVersionStore()
    revision = store.create_project("P-LEGACY", initial_snapshot())
    execution = store.record_execution(
        project_id="P-LEGACY", revision_id=revision, run_id="RUN-LEGACY",
        model_fingerprint="m", solver_fingerprint="s",
        rules_fingerprint="r", result_fingerprint="o",
    )
    store.attach_evidence(execution, "EV-LEGACY", "legacy-hash")
    loaded = load_and_classify_execution_evidence(store, execution)
    assert loaded[0]["record"] is None
    assert loaded[0]["contract_classification"]["status"] == "LEGACY_HASH_ONLY"


def test_schema_v1_database_migrates_evidence_payload_column():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute(
        "CREATE TABLE evidence_links (evidence_id TEXT PRIMARY KEY, "
        "execution_id TEXT NOT NULL, evidence_fingerprint TEXT NOT NULL, "
        "created_at TEXT NOT NULL)"
    )
    connection.execute("PRAGMA user_version=1")
    store = ProjectVersionStore(connection=connection)
    columns = {
        row[1] for row in store.db.execute("PRAGMA table_info(evidence_links)")
    }
    assert "evidence_json" in columns
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == 2
    store.close()



def _make_bound_evidence_store(project_id="P-ADVERSARIAL", run_id="RUN-ADVERSARIAL"):
    from tessera_core.assurance import create_evidence_record
    from tessera_core.structural_contracts import (
        CONTRACT_SCHEMA, contract_registry_fingerprint,
    )

    store = ProjectVersionStore()
    revision = store.create_project(project_id, initial_snapshot())
    execution = store.record_execution(
        project_id=project_id, revision_id=revision, run_id=run_id,
        model_fingerprint="model-fp", solver_fingerprint="solver-fp",
        rules_fingerprint="rules-fp", result_fingerprint="result-fp",
    )
    record = create_evidence_record(
        project_id=project_id, revision_id=revision, run_id=run_id,
        model_fingerprint="model-fp", solver_identity={"id": "solver"},
        verification={"status": "VERIFICATION_PASSED"},
        context_fingerprints={
            "graph": "a" * 64,
            "node_contracts": contract_registry_fingerprint(),
            "node_contract_schema": CONTRACT_SCHEMA,
        },
        execution_fingerprints={
            "solver": "solver-fp", "rules": "rules-fp", "result": "result-fp",
        },
    )
    return store, execution, record


def test_reload_rejects_payload_tampering_even_if_sqlite_immutability_trigger_is_bypassed():
    from tessera_core.structural_contracts import load_and_classify_execution_evidence

    store, execution, record = _make_bound_evidence_store()
    store.attach_evidence(
        execution, "EV-TAMPERED", record["integrity_sha256"], evidence_record=record
    )

    # Simulate an administrator or compromised storage layer bypassing normal
    # API protections. The immutable link remains, but its stored payload changes.
    store.db.execute("DROP TRIGGER evidence_no_update")
    tampered = dict(record)
    tampered["verification"] = {"status": "VERIFICATION_FAILED"}
    import json
    store.db.execute(
        "UPDATE evidence_links SET evidence_json=? WHERE evidence_id=?",
        (json.dumps(tampered, sort_keys=True), "EV-TAMPERED"),
    )

    loaded = load_and_classify_execution_evidence(store, execution)
    assert loaded[0]["contract_classification"] == {
        "status": "INVALID_EVIDENCE", "reason": "INTEGRITY_HASH_MISMATCH",
    }


def test_reload_rejects_direct_database_insert_with_wrong_execution_fingerprints():
    from tessera_core.assurance import create_evidence_record
    from tessera_core.structural_contracts import load_and_classify_execution_evidence

    store, execution, record = _make_bound_evidence_store()
    forged = create_evidence_record(
        project_id=record["project_id"], revision_id=record["revision_id"],
        run_id=record["run_id"], model_fingerprint=record["model_fingerprint"],
        solver_identity=record["solver_identity"], verification=record["verification"],
        context_fingerprints=record["context_fingerprints"],
        execution_fingerprints={
            "solver": "attacker-solver", "rules": "rules-fp", "result": "result-fp",
        },
    )
    # Bypass attach_evidence(), while retaining a self-consistent evidence hash.
    import json
    store.db.execute(
        "INSERT INTO evidence_links "
        "(evidence_id,execution_id,evidence_fingerprint,evidence_json,created_at) "
        "VALUES (?,?,?,?,?)",
        ("EV-DIRECT-INSERT", execution, forged["integrity_sha256"],
         json.dumps(forged, sort_keys=True), "2026-12-14T00:00:00+00:00"),
    )

    loaded = load_and_classify_execution_evidence(store, execution)
    classification = next(
        item["contract_classification"] for item in loaded
        if item["evidence_id"] == "EV-DIRECT-INSERT"
    )
    assert classification == {
        "status": "INVALID_EVIDENCE", "reason": "EXECUTION_FINGERPRINT_MISMATCH",
    }


def test_reload_marks_pre_binding_full_payload_incomplete_not_current():
    from tessera_core.assurance import create_evidence_record, stable_digest
    from tessera_core.structural_contracts import load_and_classify_execution_evidence

    store, execution, current = _make_bound_evidence_store()
    legacy = create_evidence_record(
        project_id=current["project_id"], revision_id=current["revision_id"],
        run_id=current["run_id"], model_fingerprint=current["model_fingerprint"],
        solver_identity=current["solver_identity"], verification=current["verification"],
        context_fingerprints=current["context_fingerprints"],
    )
    legacy.pop("execution_fingerprints")
    legacy.pop("integrity_sha256")
    legacy["integrity_sha256"] = stable_digest(legacy)

    import json
    store.db.execute(
        "INSERT INTO evidence_links "
        "(evidence_id,execution_id,evidence_fingerprint,evidence_json,created_at) "
        "VALUES (?,?,?,?,?)",
        ("EV-PRE-BINDING", execution, legacy["integrity_sha256"],
         json.dumps(legacy, sort_keys=True), "2026-12-14T00:00:01+00:00"),
    )

    loaded = load_and_classify_execution_evidence(store, execution)
    classification = next(
        item["contract_classification"] for item in loaded
        if item["evidence_id"] == "EV-PRE-BINDING"
    )
    assert classification == {
        "status": "INCOMPLETE_EXECUTION_BINDING",
        "reason": "EXECUTION_FINGERPRINTS_NOT_PERSISTED",
    }


def test_historical_contract_evidence_reloads_only_with_matching_execution_binding():
    from tessera_core.assurance import create_evidence_record
    from tessera_core.structural_contracts import (
        CONTRACT_SCHEMA, load_and_classify_execution_evidence,
    )

    store, execution, current = _make_bound_evidence_store(
        project_id="P-HISTORICAL", run_id="RUN-HISTORICAL"
    )
    historical_fp = "b" * 64
    historical = create_evidence_record(
        project_id=current["project_id"], revision_id=current["revision_id"],
        run_id=current["run_id"], model_fingerprint=current["model_fingerprint"],
        solver_identity=current["solver_identity"], verification=current["verification"],
        context_fingerprints={
            **current["context_fingerprints"], "node_contracts": historical_fp,
        },
        execution_fingerprints=current["execution_fingerprints"],
    )
    store.attach_evidence(
        execution, "EV-HISTORICAL", historical["integrity_sha256"],
        evidence_record=historical,
    )

    loaded = load_and_classify_execution_evidence(
        store, execution,
        known_registry_fingerprints={CONTRACT_SCHEMA: {historical_fp}},
    )
    classification = loaded[0]["contract_classification"]
    assert classification["status"] == "VALID_HISTORICAL_CONTRACT"
    assert classification["reason"] == "CONTRACT_DIFFERS_FROM_CURRENT"
