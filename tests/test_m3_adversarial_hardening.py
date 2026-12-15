"""Adversarial acceptance tests for the M3 three-member truss benchmark."""

import copy

import pytest

from tessera_adapters import opensees_truss
from tessera_adapters.opensees_truss import direct_stiffness, run_opensees
from tessera_core.production import TrussProductionWorkflow, make_truss_snapshot
from tessera_core.versioning import ProjectVersionStore


def truss_model():
    return {
        "nodes": {1: (0.0, 0.0), 2: (4.0, 0.0), 3: (2.0, 3.0)},
        "members": [
            {"id": 1, "i": 1, "j": 2, "area": 0.001},
            {"id": 2, "i": 1, "j": 3, "area": 0.001},
            {"id": 3, "i": 2, "j": 3, "area": 0.001},
        ],
        "E": 200e9,
        "supports": {1: (1, 1), 2: (0, 1)},
        "load_node": 3,
    }


def test_singular_reduced_stiffness_is_rejected_before_solver_dispatch():
    model = truss_model()
    model["supports"] = {1: (1, 1)}
    with pytest.raises(ValueError, match="UNSTABLE_OR_MECHANISM"):
        run_opensees(model, 100_000.0)


def test_solver_nonconvergence_is_reported_as_execution_failure(monkeypatch):
    model = truss_model()
    reference = direct_stiffness(model, 100_000.0)
    assert reference["displacements"][3][1] < 0.0

    monkeypatch.setattr(opensees_truss.ops, "analyze", lambda _steps: -1)
    with pytest.raises(RuntimeError, match="OPENSEES_ANALYSIS_FAILED: code -1"):
        run_opensees(model, 100_000.0)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda snapshot: snapshot.update({"unexpected": True}),
        lambda snapshot: snapshot["objects"].update({"UNDECLARED": {"payload": {}}}),
        lambda snapshot: snapshot["objects"]["TRUSS-STRUCTURE"].update({"extra": 1}),
        lambda snapshot: snapshot["objects"]["LOAD-CASE-01"]["payload"].update({"extra": 1}),
        lambda snapshot: snapshot["objects"]["LOAD-CASE-01"]["payload"].update({"load_N": True}),
    ],
    ids=[
        "unknown-root-field",
        "unknown-project-object",
        "unknown-structure-object-field",
        "unknown-load-field",
        "boolean-load",
    ],
)
def test_schema_invalid_external_project_is_rejected_before_workflow_dispatch(tmp_path, mutate):
    snapshot = make_truss_snapshot()
    mutate(snapshot)
    store = ProjectVersionStore(str(tmp_path / "invalid-project.sqlite"))
    try:
        revision = store.create_project("M3-SCHEMA-INVALID", snapshot)
        workflow = TrussProductionWorkflow(store, "M3-SCHEMA-INVALID")
        with pytest.raises((TypeError, ValueError)):
            workflow.run(revision, "M3-SCHEMA-INVALID-001")
        assert workflow.call_counts["model"] == 0
        assert workflow.call_counts["solver"] == 0
        assert workflow.call_counts["reference"] == 0
        assert workflow.call_counts["cal"] == 0
        assert workflow.call_counts["evidence"] == 0
    finally:
        store.close()


def test_valid_external_snapshot_is_not_mutated_during_validation():
    snapshot = make_truss_snapshot()
    original = copy.deepcopy(snapshot)
    store = ProjectVersionStore()
    try:
        revision = store.create_project("M3-SNAPSHOT-IMMUTABLE", snapshot)
        workflow = TrussProductionWorkflow(store, "M3-SNAPSHOT-IMMUTABLE")
        result = workflow.run(revision, "M3-SNAPSHOT-IMMUTABLE-001")
        assert result["report"] is not None
        assert snapshot == original
    finally:
        store.close()
