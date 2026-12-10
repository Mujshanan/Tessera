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

    assert all(state == "SUCCEEDED" for state in result["task_states"].values())
    report = result["report"]
    assert report["computation_status"] == "COMPUTATION_PASSED"
    assert report["verification_status"] == "VERIFICATION_PASSED"
    assert report["assurance_status"] == "LOCAL_ONLY"
    assert report["cal_verdict"] == "LOCAL_ONLY"
    assert report["evidence_status"] == "LOCAL_EVIDENCE_ONLY"
    assert report["approval_status"] == "NOT_ELIGIBLE"
    assert report["release_status"] == "NOT_RELEASEABLE"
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



def test_cal_required_without_gate_blocks_solver_and_release():
    store = ProjectVersionStore()
    revision = store.create_project("M3-CAL-REQUIRED", make_truss_snapshot())
    workflow = TrussProductionWorkflow(
        store, "M3-CAL-REQUIRED", assurance_mode="CAL_REQUIRED"
    )

    result = workflow.run(revision, "M3-CAL-REQUIRED-001")

    assert result["task_states"]["CAL_ADMISSION"] == "FAILED"
    assert result["task_states"]["SOLVER"] == "BLOCKED"
    assert result["task_states"]["REFERENCE"] == "BLOCKED"
    assert result["task_states"]["CAL"] == "BLOCKED"
    assert result["task_states"]["EVIDENCE"] == "BLOCKED"
    assert result["task_states"]["REPORT"] == "BLOCKED"
    assert result["report"] is None


def test_local_demo_cannot_be_combined_with_cal_gate(tmp_path):
    from types import SimpleNamespace

    store = ProjectVersionStore()
    with pytest.raises(ValueError, match="cannot be combined"):
        TrussProductionWorkflow(
            store,
            "M3-LOCAL-MIXED",
            cal_gate=SimpleNamespace(),
            assurance_mode="LOCAL_DEMO",
        )
