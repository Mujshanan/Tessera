import copy

import pytest

from cal import AuthorizationGrant, AuthorizationService

from tessera_adapters.cal_engine import CALStructuralGate
from tessera_core import production
from tessera_core.production import TrussProductionWorkflow, make_truss_snapshot
from tessera_core.versioning import ProjectVersionStore


def make_gate(path):
    principal = "tessera-structural-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"structural.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    return CALStructuralGate(
        path, authorization_service=authorization, principal_id=principal
    )


def test_structural_workflow_uses_real_cal_engine_and_persists_closed_runs(tmp_path):
    store = ProjectVersionStore(str(tmp_path / "tessera.sqlite"))
    revision = store.create_project("CAL-GOVERNED-TRUSS", make_truss_snapshot())
    gate = make_gate(tmp_path / "cal-evidence.sqlite")
    try:
        workflow = TrussProductionWorkflow(store, "CAL-GOVERNED-TRUSS", cal_gate=gate)
        first = workflow.run(revision, "CAL-GOVERNED-001")
        assert all(state == "SUCCEEDED" for state in first["task_states"].values()), first
        assert first["report"]["cal_verdict"] == "PASS"
        assert first["report"]["cal_ledger_valid"] is True
        assert first["report"]["cal_closure_valid"] is True
        assert first["report"]["approval_status"] == "AWAITING_ENGINEER"

        # A second Tessera run over identical numerical inputs must create a new
        # CAL authorization and closure, not reuse a prior CAL run from cache.
        second = workflow.run(revision, "CAL-GOVERNED-002")
        assert second["report"]["cal_verdict"] == "PASS"
        assert workflow.call_counts["cal"] == 2

        completed = [
            event for event in gate.ledger.replay()
            if event.event_type == "cal.run.completed"
        ]
        assert len(completed) == 2
        for event in completed:
            cal_run_id = event.payload["run_id"]
            assert gate.ledger.verify_run_closure(cal_run_id).valid
        assert gate.ledger.verify().valid
    finally:
        gate.close()
        store.close()


def test_cal_fail_verdict_is_retained_and_blocks_tessera_evidence_and_report(
    tmp_path, monkeypatch
):
    store = ProjectVersionStore()
    revision = store.create_project("CAL-FAIL-TRUSS", make_truss_snapshot())
    gate = make_gate(tmp_path / "cal-fail-ledger.sqlite")
    original = production.run_opensees

    def corrupted_solver(model, load_N):
        result = original(model, load_N)
        result = copy.deepcopy(result)
        result["axial_forces"][1] += 1000.0
        return result

    monkeypatch.setattr(production, "run_opensees", corrupted_solver)
    try:
        workflow = TrussProductionWorkflow(store, "CAL-FAIL-TRUSS", cal_gate=gate)
        result = workflow.run(revision, "CAL-FAIL-001")
        assert result["task_states"]["SOLVER"] == "SUCCEEDED"
        assert result["task_states"]["CAL"] == "FAILED"
        assert result["task_states"]["EVIDENCE"] == "BLOCKED"
        assert result["task_states"]["REPORT"] == "BLOCKED"
        assert result["report"] is None

        verification_events = [
            event for event in gate.ledger.replay()
            if event.event_type == "cal.verification.completed"
        ]
        assert len(verification_events) == 1, {"events": [event.event_type for event in gate.ledger.replay()], "failure_details": result["failure_details"]}
        assert verification_events[0].payload["verdict"] == "FAIL"
        run_events = [
            event for event in gate.ledger.replay()
            if event.event_type == "cal.run.completed"
        ]
        assert len(run_events) == 1
        assert gate.ledger.verify_run_closure(run_events[0].payload["run_id"]).valid
    finally:
        gate.close()
        store.close()


def test_cal_abstains_on_malformed_structural_result(tmp_path):
    gate = make_gate(tmp_path / "cal-abstain-ledger.sqlite")
    try:
        result = gate.evaluate(
            project_id="P-ABSTAIN",
            revision_id="R-1",
            run_id="RUN-ABSTAIN",
            model_fingerprint="a" * 64,
            solver_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
            reference_result={"displacements": {"node-x": [0.0, 0.0]},
                              "reactions": {"node-x": [0.0, 0.0]},
                              "axial_forces": {"member-x": 0.0}},
            tolerances={"displacement_m": 1e-10, "reaction_N": 1e-5, "axial_force_N": 1e-5},
        )
        assert result["status"] == "VERIFICATION_ABSTAINED"
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["cal_ledger_valid"] is True
        assert result["cal_closure_valid"] is True
    finally:
        gate.close()


def test_host_authorization_denial_is_recorded_and_abstains(tmp_path):
    principal = "unapproved-runtime"
    authorization = AuthorizationService({})
    gate = CALStructuralGate(
        tmp_path / "cal-denied-ledger.sqlite",
        authorization_service=authorization,
        principal_id=principal,
    )
    try:
        result = gate.evaluate(
            project_id="P-DENIED",
            revision_id="R-1",
            run_id="RUN-DENIED",
            model_fingerprint="b" * 64,
            solver_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
            reference_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
            tolerances={"displacement_m": 1e-10, "reaction_N": 1e-5, "axial_force_N": 1e-5},
        )
        assert result["status"] == "VERIFICATION_ABSTAINED"
        assert result["cal_verdict"] == "ABSTAIN"
        denied = [
            event for event in gate.ledger.replay()
            if event.event_type == "cal.authorization"
        ]
        assert len(denied) == 1
        assert denied[0].payload["authorized"] is False
        assert gate.ledger.verify().valid
    finally:
        gate.close()
