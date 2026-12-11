import math
import sqlite3

import pytest

from tessera_core.workflow import (
    SQLiteWorkflowCache,
    TaskDef,
    WorkflowEngine,
    stable_hash,
)


def test_stable_hash_is_independent_of_nested_mapping_insertion_order():
    left = {
        "loads": {"2": 20.0, "1": 10.0},
        "node_ids": {2: (1.0, 2.0, 3.0), 1: (0.0, 0.0, 0.0)},
    }
    right = {
        "node_ids": {1: (0.0, 0.0, 0.0), 2: (1.0, 2.0, 3.0)},
        "loads": {"1": 10.0, "2": 20.0},
    }
    assert stable_hash(left) == stable_hash(right)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_stable_hash_rejects_non_finite_floats_recursively(value):
    with pytest.raises(ValueError, match="NaN or infinity"):
        stable_hash({"analysis": {"displacements": [0.0, value]}})


def test_stable_hash_rejects_unsupported_nested_objects():
    with pytest.raises(TypeError, match="Unsupported workflow value type"):
        stable_hash({"result": {"model": object()}})


def test_stable_hash_rejects_unsupported_mapping_key_types():
    with pytest.raises(TypeError, match="Unsupported workflow mapping key type"):
        stable_hash({"outer": {(1, 2): "unsupported"}})


def test_sqlite_cache_preserves_integer_node_ids_and_tuple_coordinates():
    connection = sqlite3.connect(":memory:")
    cache = SQLiteWorkflowCache(connection)
    output = {
        "displacements": {
            101: (0.0, 0.1, 0.2),
            205: (0.3, 0.4, 0.5),
        }
    }
    fingerprint = stable_hash(output)

    cache.set("model-run", output, fingerprint)
    restored, restored_fingerprint = cache.get("model-run")

    assert restored == output
    assert restored_fingerprint == fingerprint
    assert isinstance(next(iter(restored["displacements"])), int)
    assert isinstance(restored["displacements"][101], tuple)


def test_noncanonical_nested_output_fails_workflow_task_closed():
    engine = WorkflowEngine()
    engine.add_task(TaskDef(
        task_id="bad-output",
        operation="analysis",
        version="1",
        environment="test",
        static_inputs={},
        handler=lambda context: {"result": {"unsupported": object()}},
    ))

    states = engine.run("RUN-NONCANONICAL")

    assert states == {"bad-output": "FAILED"}
    assert engine.tasks["bad-output"].output is None
    assert engine.tasks["bad-output"].output_fp is None
    assert engine.ledger.rows()[-1][2] == "FAILED"
