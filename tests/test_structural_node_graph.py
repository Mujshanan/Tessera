from __future__ import annotations

import pytest

from tessera_core.production import make_truss_snapshot
from tessera_core.structural_nodes import (
    build_truss_node_runtime,
    run_truss_node_graph,
)
from tessera_core.versioning import ProjectVersionStore


@pytest.fixture
def project():
    store = ProjectVersionStore()
    revision_id = store.create_project(
        "PROJECT-NODES-001",
        make_truss_snapshot(),
        author="test",
        message="structural node graph fixture",
    )
    yield store, revision_id
    store.close()


def test_structural_workflow_is_decomposed_into_nine_registered_nodes(project):
    store, revision_id = project
    runtime = build_truss_node_runtime(store, "PROJECT-NODES-001", revision_id)

    assert set(runtime.engine.tasks) == {
        "revision", "model", "admission", "solver", "reference",
        "quantities", "verification", "evidence", "report",
    }


def test_node_graph_runs_all_stages_and_emits_revision_bound_review_report(project):
    store, revision_id = project
    result = run_truss_node_graph(
        store, "PROJECT-NODES-001", revision_id, "RUN-NODES-001"
    )

    assert result["all_tasks_succeeded"] is True
    assert result["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert result["cal_verdict"] == "NOT_REQUIRED"
    assert result["task_states"] == {
        "revision": "SUCCEEDED",
        "model": "SUCCEEDED",
        "admission": "SUCCEEDED",
        "solver": "SUCCEEDED",
        "reference": "SUCCEEDED",
        "quantities": "SUCCEEDED",
        "verification": "SUCCEEDED",
        "evidence": "SUCCEEDED",
        "report": "SUCCEEDED",
    }
    report = result["outputs"]["report"]["report"]
    assert report["project_id"] == "PROJECT-NODES-001"
    assert report["revision_id"] == revision_id
    assert len(report["graph_fingerprint"]) == 64
    assert report["node_contract_schema"] == "TESSERA-NODE-CONTRACTS-0.1"
    assert len(report["node_contract_fingerprint"]) == 64
    evidence = result["outputs"]["evidence"]["evidence"]
    assert evidence["integrity_valid"] is True
    fingerprints = evidence["record"]["context_fingerprints"]
    assert fingerprints["graph"] == report["graph_fingerprint"]
    assert fingerprints["node_contracts"] == report["node_contract_fingerprint"]
    assert fingerprints["node_contract_schema"] == report["node_contract_schema"]
    assert report["contract_provenance_status"] == "VALID_CURRENT_CONTRACT"
    assert report["approval_status"] == "AWAITING_ENGINEER"
    assert report["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert report["graph_node_sequence"] == [
        "revision", "model", "admission", "solver", "reference",
        "quantities", "verification", "evidence", "report",
    ]


def test_stale_revision_is_rejected_before_solver_dispatch(project):
    store, revision_id = project
    runtime = build_truss_node_runtime(store, "PROJECT-NODES-001", revision_id)
    store.commit_snapshot(
        "PROJECT-NODES-001",
        make_truss_snapshot(load_N=125_000.0),
        expected_head_revision_id=revision_id,
        message="move branch head",
    )

    result = runtime.run(
        "RUN-NODES-STALE",
        revision_id=revision_id,
        external_inputs={
            "revision": {"revision_id": revision_id, "run_id": "RUN-NODES-STALE"}
        },
    )

    assert result["all_tasks_succeeded"] is False
    assert result["release_status"] == "BLOCKED"
    assert result["task_states"]["revision"] == "FAILED"
    assert "solver" not in result["outputs"]
    assert "reference" not in result["outputs"]


def test_graph_revision_mismatch_blocks_before_any_node_execution(project):
    store, revision_id = project
    runtime = build_truss_node_runtime(store, "PROJECT-NODES-001", revision_id)
    result = runtime.run(
        "RUN-NODES-WRONG-REVISION",
        revision_id="OTHER-REVISION",
        external_inputs={
            "revision": {
                "revision_id": revision_id,
                "run_id": "RUN-NODES-WRONG-REVISION",
            }
        },
    )
    assert result["release_status"] == "BLOCKED"
    assert result["cal_reason"] == "GRAPH_REVISION_MISMATCH"
    assert result["solver_or_node_execution_started"] is False


def test_solver_node_is_not_dispatched_when_cal_admission_fails(project):
    class RejectingCAL:
        def admit(self, **kwargs):
            return {"status": "REJECTED", "cal_reason": "TEST_POLICY_REJECTED"}

        def verify(self, **kwargs):
            raise AssertionError("verification must not run after rejected admission")

    store, revision_id = project
    result = run_truss_node_graph(
        store, "PROJECT-NODES-001", revision_id, "RUN-NODES-CAL-REJECT",
        cal_gate=RejectingCAL(),
    )

    assert result["all_tasks_succeeded"] is False
    assert result["release_status"] == "BLOCKED"
    assert result["task_states"]["admission"] == "FAILED"
    assert "solver" not in result["outputs"]
    assert "reference" not in result["outputs"]
