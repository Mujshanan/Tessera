import pytest

from tessera_core.graph_contract import (
    GraphEdge, NodeInstance, NodeType, PortSpec, WorkflowGraph,
)
from tessera_core.graph_runtime import (
    GraphRuntime, NodeImplementation, NodeRegistry,
)


def make_graph():
    graph = WorkflowGraph("RUNTIME-TRUSS")
    graph.register_type(NodeType(
        "source", "1", "builtin.source",
        outputs=(PortSpec("load", "number", "kN"),),
    ))
    graph.register_type(NodeType(
        "scale", "1", "builtin.scale",
        inputs=(PortSpec("load", "number", "kN"),),
        outputs=(PortSpec("design_load", "number", "kN"),),
    ))
    graph.register_type(NodeType(
        "report", "1", "builtin.report",
        inputs=(PortSpec("load", "number", "kN"),),
        outputs=(PortSpec("summary", "object"),),
    ))
    graph.add_node(NodeInstance("load_input", "source", "1",
                                 input_values={}, config={"value": 100.0}))
    graph.add_node(NodeInstance("factor", "scale", "1",
                                 config={"factor": 1.5}))
    graph.add_node(NodeInstance("report", "report", "1"))
    graph.connect(GraphEdge("load_input", "load", "factor", "load"))
    graph.connect(GraphEdge("factor", "design_load", "report", "load"))
    return graph


def make_registry():
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "source", "1", "builtin.source", "python-3.12",
        lambda inputs, config: {"load": config["value"]},
    ))
    registry.register(NodeImplementation(
        "scale", "1", "builtin.scale", "python-3.12",
        lambda inputs, config: {"design_load": inputs["load"] * config["factor"]},
    ))
    registry.register(NodeImplementation(
        "report", "1", "builtin.report", "python-3.12",
        lambda inputs, config: {"summary": {"design_load_kN": inputs["load"]}},
    ))
    return registry


def test_graph_runtime_compiles_and_executes_registered_nodes_in_order():
    graph = make_graph()
    runtime = GraphRuntime(graph, make_registry())
    result = runtime.run("RUN-001", revision_id="REV-001")
    assert result["task_states"] == {
        "load_input": "SUCCEEDED", "factor": "SUCCEEDED", "report": "SUCCEEDED"
    }
    assert result["outputs"]["report"] == {"summary": {"design_load_kN": 150.0}}
    assert result["revision_id"] == "REV-001"
    assert len(result["graph_fingerprint"]) == 64


def test_runtime_rejects_unregistered_or_mismatched_implementation():
    graph = make_graph()
    with pytest.raises(LookupError, match="No registered implementation"):
        GraphRuntime(graph, NodeRegistry())

    registry = make_registry()
    bad = NodeRegistry()
    bad.register(NodeImplementation(
        "source", "1", "different.ref", "python-3.12",
        lambda inputs, config: {"load": 1.0},
    ))
    with pytest.raises(ValueError, match="reference mismatch"):
        GraphRuntime(graph, bad)


def test_runtime_fails_closed_when_handler_returns_wrong_output_contract():
    graph = make_graph()
    registry = make_registry()
    broken = NodeRegistry()
    broken.register(NodeImplementation(
        "source", "1", "builtin.source", "python-3.12",
        lambda inputs, config: {"unexpected": 10.0},
    ))
    for key, impl in registry._implementations.items():
        if key[0] != "source":
            broken.register(impl)
    runtime = GraphRuntime(graph, broken)
    result = runtime.run("RUN-BAD-OUTPUT")
    assert result["task_states"]["load_input"] == "FAILED"
    assert result["task_states"]["factor"] == "BLOCKED"
    assert result["task_states"]["report"] == "BLOCKED"
    assert "report" not in result["outputs"]


def test_runtime_fails_closed_when_handler_output_has_wrong_type():
    graph = make_graph()
    registry = make_registry()
    broken = NodeRegistry()
    broken.register(NodeImplementation(
        "source", "1", "builtin.source", "python-3.12",
        lambda inputs, config: {"load": "100 kN"},
    ))
    for key, impl in registry._implementations.items():
        if key[0] != "source":
            broken.register(impl)
    result = GraphRuntime(graph, broken).run("RUN-BAD-TYPE")
    assert result["task_states"]["load_input"] == "FAILED"
    assert result["task_states"]["factor"] == "BLOCKED"


def test_runtime_uses_workflow_engine_revision_ledger():
    graph = make_graph()
    runtime = GraphRuntime(graph, make_registry())
    runtime.run("RUN-REVISION", revision_id="REV-42")
    rows = runtime.engine.ledger.rows()
    assert rows
    assert {row[0] for row in rows} == {"RUN-REVISION"}
    assert {row[1] for row in rows} == {"load_input", "factor", "report"}



def test_runtime_rejects_non_finite_numeric_outputs():
    graph = make_graph()
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "source", "1", "builtin.source", "python-3.12",
        lambda inputs, config: {"load": float("nan")},
    ))
    registry.register(NodeImplementation(
        "scale", "1", "builtin.scale", "python-3.12",
        lambda inputs, config: {"design_load": inputs["load"]},
    ))
    registry.register(NodeImplementation(
        "report", "1", "builtin.report", "python-3.12",
        lambda inputs, config: {"summary": {"design_load_kN": inputs["load"]}},
    ))
    result = GraphRuntime(graph, registry).run("RUN-NAN")
    assert result["task_states"]["load_input"] == "FAILED"
    assert result["task_states"]["factor"] == "BLOCKED"
    assert result["task_states"]["report"] == "BLOCKED"
