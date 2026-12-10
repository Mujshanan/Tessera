import copy

from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger

from tessera_adapters.cal_engine import CALStructuralGate
from tessera_core import production
from tessera_core.assurance import stable_digest
from tessera_core.assurance_context import make_truss_assurance_context
from tessera_core.production import (
    CAL_RULESET, TrussProductionWorkflow, build_truss_model, make_truss_snapshot,
)
from tessera_core.versioning import ProjectVersionStore


def make_gate(path, *, authorized=True):
    principal = "tessera-structural-runtime"
    grants = {}
    if authorized:
        grants[principal] = AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"structural.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    return CALStructuralGate(
        path, authorization_service=AuthorizationService(grants), principal_id=principal
    )


def read_cal_events(path):
    with EvidenceLedger(path) as ledger:
        events = ledger.replay()
        integrity = ledger.verify()
    return events, integrity


def test_structural_workflow_admits_before_solver_and_closes_sidecar_runs(tmp_path):
    store = ProjectVersionStore(str(tmp_path / "tessera.sqlite"))
    revision = store.create_project("CAL-GOVERNED-TRUSS", make_truss_snapshot())
    ledger_path = tmp_path / "cal-evidence.sqlite"
    gate = make_gate(ledger_path)
    try:
        workflow = TrussProductionWorkflow(store, "CAL-GOVERNED-TRUSS", cal_gate=gate)
        first = workflow.run(revision, "CAL-GOVERNED-001")
        assert all(state == "SUCCEEDED" for state in first["task_states"].values()), first
        assert first["report"]["cal_verdict"] == "PASS"
        assert first["report"]["cal_ledger_valid"] is True
        assert first["report"]["cal_closure_valid"] is True
        assert first["report"]["approval_status"] == "AWAITING_ENGINEER"

        second = workflow.run(revision, "CAL-GOVERNED-002")
        assert second["report"]["cal_verdict"] == "PASS"
        assert workflow.call_counts["cal_admission"] == 2
        assert workflow.call_counts["cal"] == 2

        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        admissions = [event for event in events if event.event_type == "cal.external.admitted"]
        verifications = [event for event in events if event.event_type == "cal.external.verified"]
        assert len(admissions) == 2
        assert len(verifications) == 2
        assert {event.aggregate_id for event in admissions} == {
            event.aggregate_id for event in verifications
        }
        assert all(event.payload["verdict"] == "PASS" for event in verifications)
        assert max(e.sequence for e in admissions) < max(e.sequence for e in verifications)
    finally:
        gate.close()
        store.close()


def test_cal_fail_verdict_is_retained_and_blocks_tessera_evidence_and_report(
    tmp_path, monkeypatch
):
    store = ProjectVersionStore()
    revision = store.create_project("CAL-FAIL-TRUSS", make_truss_snapshot())
    ledger_path = tmp_path / "cal-fail-ledger.sqlite"
    gate = make_gate(ledger_path)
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
        assert result["task_states"]["CAL_ADMISSION"] == "SUCCEEDED"
        assert result["task_states"]["SOLVER"] == "SUCCEEDED"
        assert result["task_states"]["CAL"] == "FAILED"
        assert result["task_states"]["EVIDENCE"] == "BLOCKED"
        assert result["task_states"]["REPORT"] == "BLOCKED"
        assert result["report"] is None

        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        verification_events = [
            event for event in events if event.event_type == "cal.external.verified"
        ]
        assert len(verification_events) == 1
        assert verification_events[0].payload["verdict"] == "FAIL"
    finally:
        gate.close()
        store.close()


def test_cal_abstains_on_malformed_structural_result(tmp_path):
    ledger_path = tmp_path / "cal-abstain-ledger.sqlite"
    gate = make_gate(ledger_path)
    tolerances = {
        "displacement_m": 1e-10, "reaction_N": 1e-5, "axial_force_N": 1e-5,
    }
    try:
        snapshot = make_truss_snapshot()
        structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
        load_case = snapshot["objects"]["LOAD-CASE-01"]["payload"]
        model = build_truss_model(structure)
        context = make_truss_assurance_context(
            project_id="P-ABSTAIN", revision_id="R-1", snapshot=snapshot,
            model=model, load_case=load_case, ruleset=CAL_RULESET,
        )
        admission = gate.admit(
            project_id="P-ABSTAIN", revision_id="R-1", run_id="RUN-ABSTAIN",
            model_fingerprint=stable_digest(model),
            model=model,
            load_case=load_case, tolerances=tolerances,
            assurance_context=context,
        )
        assert admission["status"] == "ADMITTED"
        result = gate.verify(
            admission=admission,
            solver_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
            reference_result={
                "displacements": {"node-x": [0.0, 0.0]},
                "reactions": {"node-x": [0.0, 0.0]},
                "axial_forces": {"member-x": 0.0},
            },
            tolerances=tolerances,
        )
        assert result["status"] == "VERIFICATION_ABSTAINED"
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["cal_ledger_valid"] is True
        assert result["cal_closure_valid"] is True
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [event.payload["verdict"] for event in events
                if event.event_type == "cal.external.verified"] == ["ABSTAIN"]
    finally:
        gate.close()


def test_host_authorization_denial_blocks_solver_dispatch(tmp_path):
    store = ProjectVersionStore()
    revision = store.create_project("CAL-DENIED-TRUSS", make_truss_snapshot())
    ledger_path = tmp_path / "cal-denied-ledger.sqlite"
    gate = make_gate(ledger_path, authorized=False)
    try:
        workflow = TrussProductionWorkflow(store, "CAL-DENIED-TRUSS", cal_gate=gate)
        result = workflow.run(revision, "CAL-DENIED-001")
        assert result["task_states"]["CAL_ADMISSION"] == "FAILED"
        assert result["task_states"]["SOLVER"] == "BLOCKED"
        assert result["task_states"]["REFERENCE"] == "BLOCKED"
        assert result["task_states"]["CAL"] == "BLOCKED"
        assert result["task_states"]["EVIDENCE"] == "BLOCKED"
        assert result["task_states"]["REPORT"] == "BLOCKED"

        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        denied = [event for event in events if event.event_type == "cal.authorization"]
        assert len(denied) == 1
        assert denied[0].payload["authorized"] is False
        assert not [event for event in events if event.event_type == "cal.external.admitted"]
    finally:
        gate.close()
        store.close()



def test_cal_admission_abstains_when_assurance_context_is_missing(tmp_path):
    ledger_path = tmp_path / "missing-context-ledger.sqlite"
    gate = make_gate(ledger_path)
    try:
        admission = gate.admit(
            project_id="P-MISSING-CONTEXT",
            revision_id="R-1",
            run_id="RUN-MISSING-CONTEXT",
            model_fingerprint="a" * 64,
            model={"nodes": {}, "members": []},
            load_case={"load_N": 100.0},
            tolerances={
                "displacement_m": 1e-10,
                "reaction_N": 1e-5,
                "axial_force_N": 1e-5,
            },
        )
        assert admission["status"] == "VERIFICATION_ABSTAINED"
        assert admission["cal_verdict"] == "ABSTAIN"
        assert admission["cal_reason_code"] == "CONTEXT_INCOMPLETE"
        assert "assurance_context is required" in admission["cal_reason"]
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert not [event for event in events if event.event_type == "cal.external.admitted"]
    finally:
        gate.close()
