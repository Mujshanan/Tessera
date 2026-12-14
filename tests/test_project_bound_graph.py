from __future__ import annotations

import pytest

from tessera_core.production import make_truss_snapshot
from tessera_core.structural_graph import (
    build_truss_revision_runtime,
    run_truss_revision,
)
from tessera_core.versioning import ProjectVersionStore


@pytest.fixture
def project():
    store = ProjectVersionStore()
    revision_id = store.create_project(
        "PROJECT-GRAPH-001",
        make_truss_snapshot(),
        author="test",
        message="immutable truss fixture",
    )
    yield store, revision_id
    store.close()


def test_canonical_graph_runs_the_existing_project_bound_production(project):
    store, revision_id = project
    result = run_truss_revision(
        store, "PROJECT-GRAPH-001", revision_id, "RUN-GRAPH-001"
    )

    assert result["task_states"] == {"production": "SUCCEEDED"}
    production = result["outputs"]["production"]["result"]
    assert production["project_id"] == "PROJECT-GRAPH-001"
    assert production["revision_id"] == revision_id
    assert production["revision_snapshot_fingerprint"] == store.get_revision(
        revision_id
    )["snapshot_fingerprint"]
    assert production["task_states"]["SOLVER"] == "SUCCEEDED"
    assert production["task_states"]["REFERENCE"] == "SUCCEEDED"
    assert production["task_states"]["CAL"] == "SUCCEEDED"
    assert production["report"]["approval_status"] == "AWAITING_ENGINEER"
    assert production["report"]["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert result["release_status"] == "READY_FOR_ENGINEER_REVIEW"


def test_graph_is_bound_to_one_revision_before_any_node_execution(project):
    store, revision_id = project
    runtime = build_truss_revision_runtime(
        store, "PROJECT-GRAPH-001", revision_id
    )

    result = runtime.run(
        "RUN-WRONG-REVISION",
        revision_id="NOT-THE-COMPILED-REVISION",
        external_inputs={
            "production": {
                "revision_id": "NOT-THE-COMPILED-REVISION",
                "run_id": "RUN-WRONG-REVISION",
            }
        },
    )

    assert result["release_status"] == "BLOCKED"
    assert result["cal_reason"] == "GRAPH_REVISION_MISMATCH"
    assert result["solver_or_node_execution_started"] is False


def test_graph_cannot_execute_a_revision_after_branch_head_moves(project):
    store, revision_id = project
    runtime = build_truss_revision_runtime(
        store, "PROJECT-GRAPH-001", revision_id
    )
    store.commit_snapshot(
        "PROJECT-GRAPH-001",
        make_truss_snapshot(load_N=125_000.0),
        expected_head_revision_id=revision_id,
        message="move branch head for stale-revision test",
    )

    result = runtime.run(
        "RUN-STALE-REVISION",
        revision_id=revision_id,
        external_inputs={
            "production": {
                "revision_id": revision_id,
                "run_id": "RUN-STALE-REVISION",
            }
        },
    )

    assert result["task_states"]["production"] == "FAILED"
    assert result["release_status"] == "BLOCKED"
    assert result["solver_or_node_execution_started"] is True
    # The production workflow rejects the stale revision before any solver task.
    assert result["outputs"] == {}


def test_graph_builder_rejects_revision_from_another_project(project):
    store, revision_id = project
    with pytest.raises(ValueError, match="another project"):
        build_truss_revision_runtime(store, "OTHER-PROJECT", revision_id)
