import copy

import pytest

from tessera_core.production import (
    TrussProductionWorkflow,
    make_truss_snapshot,
)
from tessera_core.versioning import ProjectVersionStore


def test_versioned_structural_production_cycle_creates_current_evidence():
    store = ProjectVersionStore()
    snapshot = make_truss_snapshot()
    revision = store.create_project("M3-PROJECT", snapshot)
    workflow = TrussProductionWorkflow(store, "M3-PROJECT")

    result = workflow.run(revision, "M3-RUN-001")

    print("M3_STATES", result["task_states"], "FAILURES", result["failure_details"])
    assert all(state == "SUCCEEDED" for state in result["task_states"].values())
    report = result["report"]
    assert report["computation_status"] == "COMPUTATION_PASSED"
    assert report["verification_status"] == "VERIFICATION_PASSED"
    assert report["evidence_status"] == "EVIDENCE_VALID"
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
