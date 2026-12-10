import copy

from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger

from tessera_adapters.cal_engine import CALStructuralGate
from tessera_core import production
from tessera_core.graph_production import GraphTrussProductionWorkflow
from tessera_core.production import make_truss_snapshot
from tessera_core.versioning import ProjectVersionStore


def make_gate(path, *, authorized=True):
    principal = "tessera-graph-structural-runtime"
    grants = {}
    if authorized:
        grants[principal] = AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"structural.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    return CALStructuralGate(
        path,
        authorization_service=AuthorizationService(grants),
        principal_id=principal,
    )


def test_graph_native_truss_vertical_slice_creates_graph_bound_current_evidence():
    store = ProjectVersionStore()
    revision = store.create_project("GRAPH-TRUSS", make_truss_snapshot())
    workflow = GraphTrussProductionWorkflow(store, "GRAPH-TRUSS")

    result = workflow.run(revision, "GRAPH-TRUSS-001")

    assert set(result["task_states"].values()) == {"SUCCEEDED"}
    assert result["report"]["computation_status"] == "COMPUTATION_PASSED"
    assert result["report"]["verification_status"] == "VERIFICATION_PASSED"
    assert result["report"]["evidence_status"] == "EVIDENCE_VALID"
    assert result["report"]["approval_status"] == "AWAITING_ENGINEER"
    assert result["report"]["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert result["report"]["graph_fingerprint"] == result["graph_fingerprint"]

    evidence = result["outputs"]["evidence"]["evidence"]
    record = evidence["record"]
    assert record["context_fingerprints"]["graph_fingerprint"] == result["graph_fingerprint"]
    assert len(record["context_fingerprints"]["solver_result"]) == 64
    assert len(record["context_fingerprints"]["reference_result"]) == 64
    assert evidence["integrity_valid"] is True
    assert store.execution_status(result["report"]["execution_id"])["status"] == "CURRENT"

    second = workflow.run(revision, "GRAPH-TRUSS-002")
    assert second["graph_fingerprint"] == result["graph_fingerprint"]
    assert second["report"]["execution_id"] != result["report"]["execution_id"]
    run_two_cache_hits = {
        row[0] for row in store.db.execute(
            "SELECT task_id FROM task_events WHERE run_id=? AND state='CACHE_HIT'",
            ("GRAPH-TRUSS-002",),
        ).fetchall()
    }
    assert {"structure", "load_case", "model", "quantities"}.issubset(run_two_cache_hits)
    assert {"admission", "verification", "evidence", "report"}.isdisjoint(
        run_two_cache_hits
    )


def test_graph_native_revision_changes_invalidate_only_dependent_calculations():
    store = ProjectVersionStore()
    initial = make_truss_snapshot()
    revision_1 = store.create_project("GRAPH-REVISION", initial)
    workflow = GraphTrussProductionWorkflow(store, "GRAPH-REVISION")
    first = workflow.run(revision_1, "GRAPH-REVISION-001")

    load_changed = copy.deepcopy(initial)
    load_changed["objects"]["LOAD-CASE-01"]["payload"]["load_N"] = 125_000.0
    revision_2 = store.commit_snapshot(
        "GRAPH-REVISION",
        load_changed,
        expected_head_revision_id=revision_1,
        message="Change apex load",
    )
    second = workflow.run(revision_2, "GRAPH-REVISION-002")

    assert second["report"] is not None
    assert second["graph_fingerprint"] != first["graph_fingerprint"]
    assert second["outputs"]["quantities"]["quantities"] == first["outputs"]["quantities"]["quantities"]
    assert second["outputs"]["model"]["model"] == first["outputs"]["model"]["model"]
    assert second["outputs"]["solver"]["solver_result"] != first["outputs"]["solver"]["solver_result"]

    cache_hits = {
        row[1] for row in store.db.execute(
            "SELECT task_id FROM task_events WHERE run_id=? AND state='CACHE_HIT'",
            ("GRAPH-REVISION-002",),
        ).fetchall()
    }
    assert {"structure", "model", "quantities"}.issubset(cache_hits)
    assert {"load_case", "solver", "reference", "verification", "evidence", "report"}.isdisjoint(cache_hits)
    assert store.execution_status(first["report"]["execution_id"])["status"] == "STALE"


def test_graph_native_section_revision_recomputes_model_and_quantities():
    store = ProjectVersionStore()
    initial = make_truss_snapshot()
    revision_1 = store.create_project("GRAPH-SECTION", initial)
    workflow = GraphTrussProductionWorkflow(store, "GRAPH-SECTION")
    first = workflow.run(revision_1, "GRAPH-SECTION-001")

    changed = copy.deepcopy(initial)
    changed["objects"]["TRUSS-STRUCTURE"]["payload"]["area_m2"] = 0.0012
    revision_2 = store.commit_snapshot(
        "GRAPH-SECTION",
        changed,
        expected_head_revision_id=revision_1,
        message="Increase member area",
    )
    second = workflow.run(revision_2, "GRAPH-SECTION-002")

    assert second["report"] is not None
    assert second["outputs"]["quantities"]["quantities"]["total_gross_volume_m3"] > (
        first["outputs"]["quantities"]["quantities"]["total_gross_volume_m3"]
    )
    cache_hits = {
        row[1] for row in store.db.execute(
            "SELECT task_id FROM task_events WHERE run_id=? AND state='CACHE_HIT'",
            ("GRAPH-SECTION-002",),
        ).fetchall()
    }
    assert "load_case" in cache_hits
    assert "structure" not in cache_hits
    assert "model" not in cache_hits
    assert "quantities" not in cache_hits


def test_incorrect_solver_result_fails_reconciliation_and_blocks_evidence(
    monkeypatch,
):
    store = ProjectVersionStore()
    revision = store.create_project("GRAPH-CORRUPT", make_truss_snapshot())
    original = production.run_opensees

    def corrupted_solver(model, load_N):
        result = copy.deepcopy(original(model, load_N))
        result["axial_forces"][1] += 1000.0
        return result

    monkeypatch.setattr(production, "run_opensees", corrupted_solver)
    result = GraphTrussProductionWorkflow(store, "GRAPH-CORRUPT").run(
        revision, "GRAPH-CORRUPT-001"
    )

    assert result["task_states"]["solver"] == "SUCCEEDED"
    assert result["task_states"]["reference"] == "SUCCEEDED"
    assert result["task_states"]["verification"] == "FAILED"
    assert result["task_states"]["evidence"] == "BLOCKED"
    assert result["task_states"]["report"] == "BLOCKED"
    assert result["report"] is None
    assert not store.db.execute("SELECT 1 FROM executions").fetchone()


def test_graph_native_workflow_uses_external_cal_and_preserves_engineer_hold(tmp_path):
    store = ProjectVersionStore(str(tmp_path / "tessera.sqlite"))
    revision = store.create_project("GRAPH-CAL", make_truss_snapshot())
    ledger_path = tmp_path / "cal-graph-ledger.sqlite"
    gate = make_gate(ledger_path)
    try:
        result = GraphTrussProductionWorkflow(
            store, "GRAPH-CAL", cal_gate=gate
        ).run(revision, "GRAPH-CAL-001")

        assert set(result["task_states"].values()) == {"SUCCEEDED"}
        assert result["report"]["cal_verdict"] == "PASS"
        assert result["report"]["approval_status"] == "AWAITING_ENGINEER"
        assert result["report"]["release_status"] == "READY_FOR_ENGINEER_REVIEW"
        second = GraphTrussProductionWorkflow(
            store, "GRAPH-CAL", cal_gate=gate
        ).run(revision, "GRAPH-CAL-002")
        assert set(second["task_states"].values()) == {"SUCCEEDED"}
        assert second["graph_fingerprint"] == result["graph_fingerprint"]
        second_cache_hits = {
            row[0] for row in store.db.execute(
                "SELECT task_id FROM task_events WHERE run_id=? AND state='CACHE_HIT'",
                ("GRAPH-CAL-002",),
            ).fetchall()
        }
        assert {"admission", "solver", "reference", "verification", "evidence", "report"}.isdisjoint(
            second_cache_hits
        )
        with EvidenceLedger(ledger_path) as ledger:
            events = ledger.replay()
            integrity = ledger.verify()
        assert integrity.valid
        admissions = [event for event in events if event.event_type == "cal.external.admitted"]
        verifications = [event for event in events if event.event_type == "cal.external.verified"]
        assert len(admissions) == 2
        assert len(verifications) == 2
        assert {event.payload["verdict"] for event in verifications} == {"PASS"}
        admission = result["outputs"]["admission"]["admission"]
        first_admission_event = next(
            event for event in admissions
            if event.payload["binding"]["run_id"] == "GRAPH-CAL-001"
        )
        first_verification_event = next(
            event for event in verifications
            if event.payload["binding_hash"] == admission["cal_binding_hash"]
        )
        assert first_admission_event.payload["task"]["inputs"]["workflow_fingerprint"] == result["graph_fingerprint"]
        assert first_admission_event.payload["binding"]["revision_id"] == revision
        assert first_admission_event.payload["binding"]["run_id"] == "GRAPH-CAL-001"
        assert first_admission_event.payload["binding_hash"] == admission["cal_binding_hash"]
        assert first_verification_event.payload["binding_hash"] == admission["cal_binding_hash"]
        assert result["outputs"]["evidence"]["evidence"]["record"][
            "context_fingerprints"
        ]["graph_fingerprint"] == result["graph_fingerprint"]
    finally:
        gate.close()
        store.close()


def test_graph_native_workflow_abstains_before_solver_when_cal_denies(tmp_path):
    store = ProjectVersionStore()
    revision = store.create_project("GRAPH-DENIED", make_truss_snapshot())
    gate = make_gate(tmp_path / "cal-denied.sqlite", authorized=False)
    try:
        result = GraphTrussProductionWorkflow(
            store, "GRAPH-DENIED", cal_gate=gate
        ).run(revision, "GRAPH-DENIED-001")
        assert result["task_states"]["admission"] == "FAILED"
        assert result["task_states"]["solver"] == "BLOCKED"
        assert result["task_states"]["reference"] == "BLOCKED"
        assert result["task_states"]["verification"] == "BLOCKED"
        assert result["task_states"]["evidence"] == "BLOCKED"
        assert result["task_states"]["report"] == "BLOCKED"
        assert result["report"] is None
    finally:
        gate.close()
        store.close()
