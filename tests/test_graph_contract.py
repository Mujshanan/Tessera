import pytest

from tessera_core.graph_contract import (
    GraphEdge, NodeInstance, NodeType, PortSpec, WorkflowGraph,
)


def make_graph():
    graph = WorkflowGraph("TRUSS-001")
    graph.register_type(NodeType(
        "input", "1", "builtin.input",
        outputs=(PortSpec("load", "number", "kN"),),
    ))
    graph.register_type(NodeType(
        "solver", "1", "adapter.opensees.truss",
        inputs=(PortSpec("load", "number", "kN"),),
        outputs=(PortSpec("displacement", "number", "mm"),),
    ))
    graph.register_type(NodeType(
        "report", "1", "builtin.report",
        inputs=(PortSpec("displacement", "number", "mm"),),
    ))
    graph.add_node(NodeInstance("loads", "input", "1", input_values={}))
    graph.add_node(NodeInstance("analysis", "solver", "1"))
    graph.add_node(NodeInstance("report", "report", "1"))
    graph.connect(GraphEdge("loads", "load", "analysis", "load"))
    graph.connect(GraphEdge("analysis", "displacement", "report", "displacement"))
    return graph


def test_graph_validates_and_returns_deterministic_topological_order():
    graph = make_graph()
    assert graph.validate() == ["loads", "analysis", "report"]
    assert graph.fingerprint == graph.fingerprint
    assert len(graph.fingerprint) == 64


def test_graph_serialization_is_canonical_and_includes_exact_node_versions():
    graph = make_graph()
    snapshot = graph.to_dict()
    assert snapshot["schema"] == "TESSERA-WORKFLOW-GRAPH-0.1"
    assert [node["type_version"] for node in snapshot["nodes"]] == ["1", "1", "1"]
    assert snapshot["edges"][0] == {
        "source_node": "analysis", "source_port": "displacement",
        "target_node": "report", "target_port": "displacement",
    }


def test_graph_rejects_unit_mismatch_and_requires_explicit_conversion_node():
    graph = WorkflowGraph("BAD-UNITS")
    graph.register_type(NodeType("a", "1", "a", outputs=(PortSpec("x", "number", "N"),)))
    graph.register_type(NodeType("b", "1", "b", inputs=(PortSpec("x", "number", "kN"),)))
    graph.add_node(NodeInstance("a1", "a", "1"))
    graph.add_node(NodeInstance("b1", "b", "1"))
    graph.connect(GraphEdge("a1", "x", "b1", "x"))
    with pytest.raises(ValueError, match="unit mismatch"):
        graph.validate()


def test_graph_rejects_type_mismatch_and_multiple_producers():
    graph = WorkflowGraph("BAD-TYPES")
    graph.register_type(NodeType("num", "1", "num", outputs=(PortSpec("x", "number"),)))
    graph.register_type(NodeType("text", "1", "text", outputs=(PortSpec("x", "string"),)))
    graph.register_type(NodeType("sink", "1", "sink", inputs=(PortSpec("x", "number"),)))
    graph.add_node(NodeInstance("n", "num", "1"))
    graph.add_node(NodeInstance("s", "text", "1"))
    graph.add_node(NodeInstance("z", "sink", "1"))
    graph.connect(GraphEdge("n", "x", "z", "x"))
    graph.connect(GraphEdge("s", "x", "z", "x"))
    with pytest.raises(ValueError, match="type mismatch|multiple producers"):
        graph.validate()


def test_graph_rejects_unbound_required_inputs_and_bad_literal_values():
    graph = WorkflowGraph("MISSING")
    graph.register_type(NodeType("source", "1", "source",
                                 inputs=(PortSpec("n", "number"),)))
    graph.add_node(NodeInstance("source1", "source", "1"))
    with pytest.raises(ValueError, match="unbound"):
        graph.validate()

    graph2 = WorkflowGraph("BAD-LITERAL")
    graph2.register_type(NodeType("source", "1", "source",
                                  inputs=(PortSpec("n", "number"),)))
    graph2.add_node(NodeInstance("source1", "source", "1", input_values={"n": float("nan")}))
    with pytest.raises(ValueError, match="finite number"):
        graph2.validate()


def test_graph_rejects_cycles_and_unknown_ports():
    graph = WorkflowGraph("CYCLE")
    graph.register_type(NodeType("pass", "1", "pass",
                                 inputs=(PortSpec("in", "number"),),
                                 outputs=(PortSpec("out", "number"),)))
    graph.add_node(NodeInstance("a", "pass", "1"))
    graph.add_node(NodeInstance("b", "pass", "1"))
    graph.connect(GraphEdge("a", "out", "b", "in"))
    graph.connect(GraphEdge("b", "out", "a", "in"))
    with pytest.raises(ValueError, match="cycle"):
        graph.validate()

    graph2 = WorkflowGraph("UNKNOWN-PORT")
    graph2.register_type(NodeType("pass", "1", "pass",
                                  outputs=(PortSpec("out", "number"),)))
    graph2.add_node(NodeInstance("a", "pass", "1"))
    graph2.add_node(NodeInstance("b", "pass", "1"))
    graph2.connect(GraphEdge("a", "missing", "b", "missing"))
    with pytest.raises(ValueError, match="Unknown output port"):
        graph2.validate()


def test_graph_requires_registered_version_and_unique_ids():
    graph = WorkflowGraph("VERSIONS")
    graph.register_type(NodeType("op", "1", "op"))
    with pytest.raises(ValueError, match="Unregistered"):
        graph.add_node(NodeInstance("x", "op", "2"))
    graph.add_node(NodeInstance("x", "op", "1"))
    with pytest.raises(ValueError, match="Duplicate node ID"):
        graph.add_node(NodeInstance("x", "op", "1"))
