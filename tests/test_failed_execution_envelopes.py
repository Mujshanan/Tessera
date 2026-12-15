import json

import pytest

from tessera_core.assurance import stable_digest
from tessera_core.candidate_manifest import create_candidate_manifest
from tessera_core.candidate_manifest_lifecycle import CandidateManifestLifecycle
from tessera_core.production import TrussProductionWorkflow, make_truss_snapshot
from tessera_core.versioning import ProjectVersionStore


def _manifest(store, project_id, revision_id, snapshot):
    revision = store.get_revision(revision_id)
    return create_candidate_manifest(
        candidate_id="M3-TRUSS-PRODUCTION",
        candidate_version="0.1.0",
        project_id=project_id,
        revision_id=revision_id,
        revision_fingerprint=revision["snapshot_fingerprint"],
        design_basis_fingerprint=stable_digest({"fixture": "M3"}),
        input_fingerprint=stable_digest({
            "structure": snapshot["objects"]["TRUSS-STRUCTURE"]["payload"],
            "load_case": snapshot["objects"]["LOAD-CASE-01"]["payload"],
        }),
        dependencies=[{
            "kind": "solver",
            "identity": "OpenSeesPy",
            "version": "3.8.0.0",
            "sha256": "a" * 64,
        }],
    )


def test_solver_failure_persists_failed_envelope_without_evidence_or_reuse(
    tmp_path, monkeypatch
):
    database = tmp_path / "failed-execution.sqlite"
    store = ProjectVersionStore(str(database))
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-FAILED-AUDIT", snapshot)
    manifest = _manifest(store, "M3-FAILED-AUDIT", revision, snapshot)

    def fail_solver(*args, **kwargs):
        raise RuntimeError("simulated OpenSees nonconvergence")

    monkeypatch.setattr("tessera_core.production.run_opensees", fail_solver)
    workflow = TrussProductionWorkflow(store, "M3-FAILED-AUDIT")
    result = workflow.run(
        revision, "M3-FAILED-AUDIT-001", candidate_manifest=manifest
    )

    assert result["report"] is None
    assert result["task_states"]["SOLVER"] == "FAILED"
    failed = result["failed_execution"]
    assert failed["execution_status"] == "FAILED"
    assert failed["evidence_created"] is False
    assert failed["candidate_provenance_status"] == "BOUND"
    assert failed["candidate_binding_status"] == "BOUND"

    execution_id = failed["execution_id"]
    envelope = store.get_execution_envelope(execution_id)
    assert envelope["execution_status"] == "FAILED"
    assert envelope["output_hash"] is None
    assert envelope["cal_verdict"] == "ABSTAIN"
    assert store.db.execute(
        "SELECT COUNT(*) FROM evidence_links WHERE execution_id=?",
        (execution_id,),
    ).fetchone()[0] == 0

    lifecycle = CandidateManifestLifecycle(store.db)
    reuse = lifecycle.evaluate_reuse(execution_id, manifest)
    assert reuse == {
        "status": "UNKNOWN",
        "reason": "EXECUTION_NOT_SUCCESSFUL",
    }
    store.close()

    reopened = ProjectVersionStore(str(database))
    restored = reopened.get_execution_envelope(execution_id)
    assert restored == envelope
    assert CandidateManifestLifecycle(reopened.db).evaluate_reuse(
        execution_id, manifest
    )["reason"] == "EXECUTION_NOT_SUCCESSFUL"
    reopened.close()


def test_invalid_model_input_gets_failed_envelope_but_never_evidence():
    store = ProjectVersionStore()
    snapshot = make_truss_snapshot()
    snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]["area_m2"] = 0.0
    revision = store.create_project("M3-MODEL-FAIL", snapshot)
    workflow = TrussProductionWorkflow(store, "M3-MODEL-FAIL")

    result = workflow.run(revision, "M3-MODEL-FAIL-001")
    assert result["task_states"]["MODEL"] == "FAILED"
    failed = result["failed_execution"]
    assert failed["execution_status"] == "FAILED"
    envelope = store.get_execution_envelope(failed["execution_id"])
    assert envelope["output_hash"] is None
    assert envelope["cal_verdict"] == "ABSTAIN"
    assert store.db.execute(
        "SELECT COUNT(*) FROM evidence_links WHERE execution_id=?",
        (failed["execution_id"],),
    ).fetchone()[0] == 0
    assert failed["candidate_binding_status"] == "UNKNOWN"
    store.close()
