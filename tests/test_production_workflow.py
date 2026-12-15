import copy
import sqlite3

import pytest

from tessera_core.production import (
    TrussProductionWorkflow,
    make_truss_snapshot,
)
from tessera_core.assurance import stable_digest
from tessera_core.candidate_manifest import create_candidate_manifest
from tessera_core.candidate_manifest_lifecycle import CandidateManifestLifecycle
from tessera_core.versioning import ProjectVersionStore


def test_versioned_structural_production_cycle_creates_current_evidence():
    store = ProjectVersionStore()
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-PROJECT", snapshot)
    workflow = TrussProductionWorkflow(store, "M3-PROJECT")

    result = workflow.run(revision, "M3-RUN-001")

    assert all(state == "SUCCEEDED" for state in result["task_states"].values())
    report = result["report"]
    assert report["computation_status"] == "COMPUTATION_PASSED"
    assert report["verification_status"] == "VERIFICATION_PASSED"
    assert report["evidence_status"] == "EVIDENCE_VALID"
    assert report["candidate_provenance_status"] == "UNKNOWN"
    assert report["approval_status"] == "AWAITING_ENGINEER"
    assert report["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert report["quantity_summary"]["total_gross_volume_m3"] > 0
    execution = store.execution_status(report["execution_id"])
    assert execution["status"] == "CURRENT"
    assert execution["evidence"][0]["evidence_id"] == "EVIDENCE-M3-RUN-001"


def test_load_revision_reruns_analysis_but_reuses_model_and_quantities():
    store = ProjectVersionStore()
    first_snapshot = make_truss_snapshot()
    r1 = store.create_project("M3-SELECTIVE", first_snapshot)
    workflow = TrussProductionWorkflow(store, "M3-SELECTIVE")
    first = workflow.run(r1, "M3-SELECTIVE-001")
    assert first["report"] is not None
    counts_1 = dict(workflow.call_counts)

    revised = copy.deepcopy(first_snapshot)
    revised["objects"]["LOAD-CASE-01"]["payload"]["load_N"] = 125_000.0
    r2 = store.commit_snapshot(
        "M3-SELECTIVE", revised, expected_head_revision_id=r1,
        message="Increase apex load",
    )
    second = workflow.run(r2, "M3-SELECTIVE-002")
    assert all(state == "SUCCEEDED" for state in second["task_states"].values())
    counts_2 = workflow.call_counts

    assert counts_2["model"] == counts_1["model"]
    assert counts_2["quantities"] == counts_1["quantities"]
    for task in ("solver", "reference", "cal", "evidence", "report"):
        assert counts_2[task] == counts_1[task] + 1

    assert store.execution_status(first["report"]["execution_id"])["status"] == "STALE"
    assert store.execution_status(second["report"]["execution_id"])["status"] == "CURRENT"


def test_structure_revision_regenerates_model_and_quantity_takeoff():
    store = ProjectVersionStore()
    first_snapshot = make_truss_snapshot()
    r1 = store.create_project("M3-GEOMETRY", first_snapshot)
    workflow = TrussProductionWorkflow(store, "M3-GEOMETRY")
    first = workflow.run(r1, "M3-GEOMETRY-001")
    volume_1 = first["report"]["quantity_summary"]["total_gross_volume_m3"]
    counts_1 = dict(workflow.call_counts)

    revised = copy.deepcopy(first_snapshot)
    revised["objects"]["TRUSS-STRUCTURE"]["payload"]["area_m2"] = 0.0012
    r2 = store.commit_snapshot(
        "M3-GEOMETRY", revised, expected_head_revision_id=r1,
        message="Increase member area",
    )
    second = workflow.run(r2, "M3-GEOMETRY-002")
    volume_2 = second["report"]["quantity_summary"]["total_gross_volume_m3"]
    assert volume_2 > volume_1
    assert workflow.call_counts["model"] == counts_1["model"] + 1
    assert workflow.call_counts["quantities"] == counts_1["quantities"] + 1
    assert workflow.call_counts["solver"] == counts_1["solver"] + 1


def test_invalid_structure_fails_closed_before_solver_and_evidence():
    store = ProjectVersionStore()
    snapshot = make_truss_snapshot()
    snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]["area_m2"] = 0.0
    revision = store.create_project("M3-INVALID", snapshot)
    workflow = TrussProductionWorkflow(store, "M3-INVALID")

    result = workflow.run(revision, "M3-INVALID-001")
    states = result["task_states"]
    assert states["MODEL"] == "FAILED"
    assert states["SOLVER"] == "BLOCKED"
    assert states["REFERENCE"] == "BLOCKED"
    assert states["QUANTITIES"] == "BLOCKED"
    assert states["CAL"] == "BLOCKED"
    assert states["EVIDENCE"] == "BLOCKED"
    assert states["REPORT"] == "BLOCKED"
    assert result["report"] is None


def test_workflow_refuses_to_execute_a_non_head_revision():
    store = ProjectVersionStore()
    r1 = store.create_project("M3-HEAD", make_truss_snapshot())
    revised = make_truss_snapshot(load_N=110_000.0)
    r2 = store.commit_snapshot("M3-HEAD", revised, expected_head_revision_id=r1)
    workflow = TrussProductionWorkflow(store, "M3-HEAD")
    with pytest.raises(ValueError, match="branch head"):
        workflow.run(r1, "M3-OLD-REVISION")
    assert store.branch_head("M3-HEAD")["revision_id"] == r2


def test_workflow_cache_and_execution_ledger_survive_process_restart(tmp_path):
    database = tmp_path / "m3-durable-project.sqlite"
    store = ProjectVersionStore(str(database))
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-DURABLE", snapshot)

    first_workflow = TrussProductionWorkflow(store, "M3-DURABLE")
    first = first_workflow.run(revision, "M3-DURABLE-001")
    assert first["report"] is not None
    first_execution = first["report"]["execution_id"]
    store.close()

    reopened_store = ProjectVersionStore(str(database))
    second_workflow = TrussProductionWorkflow(reopened_store, "M3-DURABLE")
    second = second_workflow.run(revision, "M3-DURABLE-002")
    assert second["report"] is not None

    # Cached typed outputs are restored from SQLite; only revision/run-specific
    # evidence and the report are regenerated.
    for task in ("model", "solver", "reference", "quantities", "cal"):
        assert second_workflow.call_counts[task] == 0
    assert second_workflow.call_counts["evidence"] == 1
    assert second_workflow.call_counts["report"] == 1

    assert reopened_store.execution_status(first_execution)["status"] == "CURRENT"
    assert reopened_store.execution_status(second["report"]["execution_id"])["status"] == "CURRENT"
    event_count = reopened_store.db.execute(
        "SELECT COUNT(*) FROM task_events"
    ).fetchone()[0]
    cache_count = reopened_store.db.execute(
        "SELECT COUNT(*) FROM workflow_cache"
    ).fetchone()[0]
    assert event_count > 0
    assert cache_count >= 7

    # After restart, a load-only revision must be able to consume the cached
    # model (including integer node IDs and tuple coordinates) and rerun analysis.
    changed_load = make_truss_snapshot(load_N=130_000.0)
    r2 = reopened_store.commit_snapshot(
        "M3-DURABLE", changed_load, expected_head_revision_id=revision,
        message="Change load after process restart",
    )
    third = second_workflow.run(r2, "M3-DURABLE-003")
    assert third["report"] is not None
    assert second_workflow.call_counts["model"] == 0
    assert second_workflow.call_counts["quantities"] == 0
    assert second_workflow.call_counts["solver"] == 1
    assert second_workflow.call_counts["reference"] == 1
    assert second_workflow.call_counts["cal"] == 1
    reopened_store.close()



def _m3_candidate_manifest(store, project_id, revision_id, snapshot, solver_digest):
    revision = store.get_revision(revision_id)
    structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
    load_case = snapshot["objects"]["LOAD-CASE-01"]["payload"]
    return create_candidate_manifest(
        candidate_id="M3-TRUSS-PRODUCTION",
        candidate_version="0.1.0",
        project_id=project_id,
        revision_id=revision_id,
        revision_fingerprint=revision["snapshot_fingerprint"],
        design_basis_fingerprint=stable_digest({
            "fixture": "M3-3-member-truss",
            "scope": "verification-fixture-not-design-code-check",
        }),
        input_fingerprint=stable_digest({
            "structure": structure,
            "load_case": load_case,
        }),
        dependencies=[
            {
                "kind": "solver",
                "identity": "OpenSeesPy",
                "version": "3.8.0.0",
                "sha256": solver_digest,
            },
            {
                "kind": "ruleset",
                "identity": "truss-independent-reconciliation",
                "version": "0.1",
                "sha256": "b" * 64,
            },
        ],
    )


def test_m3_execution_is_hash_bound_to_candidate_manifest_and_reuse_is_fail_closed():
    store = ProjectVersionStore()
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-MANIFEST", snapshot)
    workflow = TrussProductionWorkflow(store, "M3-MANIFEST")
    first_manifest = _m3_candidate_manifest(
        store, "M3-MANIFEST", revision, snapshot, "a" * 64
    )

    first = workflow.run(
        revision, "M3-MANIFEST-001", candidate_manifest=first_manifest
    )
    assert first["report"] is not None
    assert first["report"]["candidate_provenance_status"] == "BOUND"
    first_execution = first["report"]["execution_id"]
    lifecycle = CandidateManifestLifecycle(store.db)
    recorded = lifecycle.recorded_manifest(first_execution)
    assert recorded["status"] == "BOUND"
    assert recorded["manifest_sha256"] == first_manifest["manifest_sha256"]
    assert lifecycle.evaluate_reuse(first_execution, first_manifest)["status"] == "VALID"

    counts_before = dict(workflow.call_counts)
    changed_manifest = _m3_candidate_manifest(
        store, "M3-MANIFEST", revision, snapshot, "c" * 64
    )
    second = workflow.run(
        revision, "M3-MANIFEST-002", candidate_manifest=changed_manifest
    )
    assert second["report"] is not None
    assert workflow.call_counts["model"] == counts_before["model"] + 1
    assert workflow.call_counts["solver"] == counts_before["solver"] + 1
    assert workflow.call_counts["reference"] == counts_before["reference"] + 1
    assert lifecycle.evaluate_reuse(first_execution, changed_manifest)["status"] == "STALE"


def test_m3_rejects_candidate_manifest_with_wrong_input_fingerprint_before_execution():
    store = ProjectVersionStore()
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-MANIFEST-INVALID", snapshot)
    workflow = TrussProductionWorkflow(store, "M3-MANIFEST-INVALID")
    manifest = _m3_candidate_manifest(
        store, "M3-MANIFEST-INVALID", revision, snapshot, "a" * 64
    )
    manifest = create_candidate_manifest(
        candidate_id=manifest["candidate_id"],
        candidate_version=manifest["candidate_version"],
        project_id=manifest["project_id"],
        revision_id=manifest["revision_id"],
        revision_fingerprint=manifest["revision_fingerprint"],
        design_basis_fingerprint=manifest["design_basis_fingerprint"],
        input_fingerprint="f" * 64,
        dependencies=manifest["dependencies"],
    )

    with pytest.raises(ValueError, match="input_fingerprint"):
        workflow.run(
            revision, "M3-MANIFEST-INVALID-001", candidate_manifest=manifest
        )
    assert workflow.call_counts["solver"] == 0
    assert store.db.execute("SELECT COUNT(*) FROM executions").fetchone()[0] == 0


def test_m3_persists_envelope_and_candidate_binding_receipt_across_restart(tmp_path):
    database = tmp_path / "m3-envelope-binding.sqlite"
    store = ProjectVersionStore(str(database))
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-ENVELOPE", snapshot)
    manifest = _m3_candidate_manifest(
        store, "M3-ENVELOPE", revision, snapshot, "a" * 64
    )
    workflow = TrussProductionWorkflow(store, "M3-ENVELOPE")
    result = workflow.run(
        revision, "M3-ENVELOPE-001", candidate_manifest=manifest
    )
    report = result["report"]
    assert report is not None
    assert report["candidate_provenance_status"] == "BOUND"
    assert report["candidate_binding_status"] == "BOUND"
    assert report["execution_envelope_sha256"]
    assert report["candidate_binding_sha256"]

    execution_id = report["execution_id"]
    envelope = store.get_execution_envelope(execution_id)
    assert envelope["execution_id"] == execution_id
    assert envelope["revision_id"] == revision
    assert envelope["input_hash"] == stable_digest({
        "structure": snapshot["objects"]["TRUSS-STRUCTURE"]["payload"],
        "load_case": snapshot["objects"]["LOAD-CASE-01"]["payload"],
    })
    lifecycle = CandidateManifestLifecycle(store.db)
    receipt = lifecycle.recorded_execution_candidate_binding(execution_id, envelope)
    assert receipt["status"] == "BOUND"
    assert receipt["receipt"]["candidate_manifest_sha256"] == manifest["manifest_sha256"]
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "UPDATE execution_candidate_binding_receipts SET binding_sha256=? WHERE execution_id=?",
            ("0" * 64, execution_id),
        )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "DELETE FROM execution_candidate_binding_receipts WHERE execution_id=?",
            (execution_id,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        store.db.execute(
            "DELETE FROM execution_envelopes WHERE execution_id=?",
            (execution_id,),
        )
    store.close()

    reopened = ProjectVersionStore(str(database))
    reopened_lifecycle = CandidateManifestLifecycle(reopened.db)
    restored_envelope = reopened.get_execution_envelope(execution_id)
    restored_receipt = reopened_lifecycle.recorded_execution_candidate_binding(
        execution_id, restored_envelope
    )
    assert restored_envelope == envelope
    assert restored_receipt["status"] == "BOUND"
    assert restored_receipt["receipt"]["binding_sha256"] == report["candidate_binding_sha256"]
    reopened.close()


def test_verify_correct_reverify_creates_new_bound_evidence_without_reusing_old_pass():
    store = ProjectVersionStore()
    first_snapshot = make_truss_snapshot()
    first_revision = store.create_project("M3-REVERIFY", first_snapshot)
    workflow = TrussProductionWorkflow(store, "M3-REVERIFY")
    lifecycle = CandidateManifestLifecycle(store.db)

    first_manifest = _m3_candidate_manifest(
        store, "M3-REVERIFY", first_revision, first_snapshot, "a" * 64
    )
    first = workflow.run(
        first_revision, "M3-REVERIFY-001", candidate_manifest=first_manifest
    )
    first_execution = first["report"]["execution_id"]
    assert first["report"]["candidate_binding_status"] == "BOUND"
    assert lifecycle.evaluate_reuse(first_execution, first_manifest)["status"] == "VALID"

    corrected_snapshot = copy.deepcopy(first_snapshot)
    corrected_snapshot["objects"]["LOAD-CASE-01"]["payload"]["load_N"] = 125_000.0
    corrected_revision = store.commit_snapshot(
        "M3-REVERIFY", corrected_snapshot,
        expected_head_revision_id=first_revision,
        message="Correct apex load candidate",
    )
    corrected_manifest = _m3_candidate_manifest(
        store, "M3-REVERIFY", corrected_revision, corrected_snapshot, "a" * 64
    )
    assert lifecycle.evaluate_reuse(first_execution, corrected_manifest)["status"] == "STALE"

    corrected = workflow.run(
        corrected_revision, "M3-REVERIFY-002",
        candidate_manifest=corrected_manifest,
    )
    corrected_execution = corrected["report"]["execution_id"]
    assert corrected["report"]["candidate_binding_status"] == "BOUND"
    assert corrected_execution != first_execution
    assert lifecycle.evaluate_reuse(corrected_execution, corrected_manifest)["status"] == "VALID"

    old_envelope = store.get_execution_envelope(first_execution)
    new_envelope = store.get_execution_envelope(corrected_execution)
    old_receipt = lifecycle.recorded_execution_candidate_binding(
        first_execution, old_envelope
    )
    new_receipt = lifecycle.recorded_execution_candidate_binding(
        corrected_execution, new_envelope
    )
    assert old_receipt["status"] == "BOUND"
    assert new_receipt["status"] == "BOUND"
    assert old_receipt["receipt"]["candidate_manifest_sha256"] != (
        new_receipt["receipt"]["candidate_manifest_sha256"]
    )
    assert store.execution_status(first_execution)["status"] == "STALE"
    assert store.execution_status(corrected_execution)["status"] == "CURRENT"
