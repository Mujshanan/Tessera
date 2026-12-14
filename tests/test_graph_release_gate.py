import pytest

from tessera_core.graph_contract import NodeInstance, NodeType, WorkflowGraph
from tessera_core.graph_runtime import GraphRuntime, NodeImplementation, NodeRegistry


def test_failed_exempt_graph_cannot_be_marked_ready_for_engineer_review():
    graph = WorkflowGraph("G-FAILED-EXEMPT")
    graph.register_type(NodeType(
        "failing", "1", "failing.impl",
        cal_policy="exempt",
    ))
    graph.add_node(NodeInstance("failing", "failing", "1"))
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "failing", "1", "failing.impl", "test",
        lambda inputs, config: (_ for _ in ()).throw(RuntimeError("expected failure")),
    ))

    result = GraphRuntime(graph, registry).run("RUN-FAILED-EXEMPT")

    assert result["task_states"]["failing"] == "FAILED"
    assert result["all_tasks_succeeded"] is False
    assert result["cal_verdict"] == "NOT_REQUIRED"
    assert result["release_status"] == "BLOCKED"
