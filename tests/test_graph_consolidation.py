import pytest

from tessera_core.graph_contract import (
    ExternalInputContract, GraphEdge, NodeInstance, NodeType, PortSpec, WorkflowGraph,
)
from tessera_core.graph_import import graph_from_envelope
from tessera_core.graph_runtime import GraphRuntime, NodeImplementation, NodeRegistry


def _graph():
    graph = WorkflowGraph("G-1")
    graph.register_type(NodeType("source", "1", "source.impl",
        outputs=(PortSpec("value", "number", "kN"),)))
    graph.register_type(NodeType("scale", "1", "scale.impl",
        inputs=(PortSpec("value", "number", "kN"),),
        outputs=(PortSpec("result", "number", "kN"),)))
    graph.add_node(NodeInstance("source", "source", "1", config={"value": 10.0}))
    graph.add_node(NodeInstance("scale", "scale", "1", config={"factor": 2.0}))
    graph.connect(GraphEdge("source", "value", "scale", "value"))
    return graph


def _registry():
    registry = NodeRegistry()
    registry.register(NodeImplementation("source", "1", "source.impl", "py312",
        lambda inputs, config: {"value": config["value"]}))
    registry.register(NodeImplementation("scale", "1", "scale.impl", "py312",
        lambda inputs, config: {"result": inputs["value"] * config["factor"]}))
    return registry


def test_runtime_uses_a_frozen_graph_snapshot_and_fingerprint():
    graph = _graph()
    runtime = GraphRuntime(graph, _registry())
    fingerprint = runtime.run("RUN-SNAPSHOT")["graph_fingerprint"]
    graph.nodes["source"] = NodeInstance("source", "source", "1", config={"value": 99.0})
    graph.register_type(NodeType("unused", "1", "unused.impl"))
    result = runtime.run("RUN-SNAPSHOT-2")
    assert result["graph_fingerprint"] == fingerprint
    assert result["outputs"]["scale"] == {"result": 20.0}


def test_node_configuration_is_recursively_immutable():
    config = {"nested": {"items": [1, 2]}}
    node = NodeInstance("n", "x", "1", config=config)
    config["nested"]["items"].append(3)
    assert node.config["nested"]["items"] == (1, 2)
    with pytest.raises(TypeError):
        node.config["nested"]["new"] = True


def test_fingerprint_ignores_unused_node_type_registrations():
    graph = _graph()
    before = graph.fingerprint
    graph.register_type(NodeType("unused", "1", "unused.impl"))
    assert graph.fingerprint == before


def test_fingerprint_changes_when_used_manifest_version_or_config_changes():
    graph = _graph()
    before = graph.fingerprint
    graph.nodes["source"] = NodeInstance("source", "source", "1", config={"value": 11.0})
    assert graph.fingerprint != before


def test_runtime_executes_only_through_workflow_engine():
    result = GraphRuntime(_graph(), _registry()).run("RUN-ONLY-ENGINE")
    assert result["task_states"] == {"source": "SUCCEEDED", "scale": "SUCCEEDED"}
    assert result["outputs"]["scale"] == {"result": 20.0}


def test_external_input_contract_is_bound_at_run_time():
    graph = WorkflowGraph("G-EXT")
    graph.register_type(NodeType("input", "1", "input.impl",
        inputs=(PortSpec("load", "number", "kN"),),
        outputs=(PortSpec("load_out", "number", "kN"),)))
    graph.add_node(NodeInstance("loads", "input", "1"))
    graph.declare_external_input(ExternalInputContract("loads", "load", "project://loads"))
    registry = NodeRegistry()
    registry.register(NodeImplementation("input", "1", "input.impl", "py312",
        lambda inputs, config: {"load_out": inputs["load"]}))
    runtime = GraphRuntime(graph, registry)
    with pytest.raises(ValueError, match="External input nodes mismatch"):
        runtime.run("RUN-MISSING-EXT")
    result = runtime.run("RUN-EXT", external_inputs={"loads": {"load": 42.0}})
    assert result["outputs"]["loads"] == {"load_out": 42.0}


def test_editor_envelope_import_maps_to_one_canonical_runtime_model():
    envelope = {
        "contract_version": "0.1",
        "graph_id": "DIFY-1",
        "graph_revision": "rev-1",
        "project_id": "P-1",
        "source": {"editor": "dify", "workflow_id": "wf-1",
                   "workflow_revision": "1", "imported_at": "2026-12-11T00:00:00Z"},
        "nodes": [
            {"node_id": "n1", "type_id": "source", "version": "1",
             "config": {"value": 5.0}},
            {"node_id": "n2", "type_id": "scale", "version": "1",
             "config": {"factor": 3.0}},
        ],
        "edges": [{"source": {"node_id": "n1", "port": "value"},
                   "target": {"node_id": "n2", "port": "value"}}],
    }
    manifests = {
        ("source", "1"): {"type_id": "source", "version": "1",
            "implementation_ref": "source.impl",
            "outputs": [{"name": "value", "data_type": "number", "unit": "kN"}]},
        ("scale", "1"): {"type_id": "scale", "version": "1",
            "implementation_ref": "scale.impl",
            "inputs": [{"name": "value", "data_type": "number", "unit": "kN"}],
            "outputs": [{"name": "result", "data_type": "number", "unit": "kN"}]},
        ("unused", "1"): {"type_id": "unused", "version": "1"},
    }
    graph = graph_from_envelope(envelope, manifests)
    assert graph.project_id == "P-1"
    assert graph.graph_revision == "rev-1"
    assert set(graph.node_types) == {("source", "1"), ("scale", "1")}
    result = GraphRuntime(graph, _registry()).run("RUN-IMPORTED")
    assert result["outputs"]["n2"] == {"result": 15.0}


def test_semantic_port_contract_rejects_domain_and_provenance_mismatch():
    graph = WorkflowGraph("G-SEMANTIC")
    graph.register_type(NodeType("src", "1", "src",
        outputs=(PortSpec("model", "object", domain="structural",
                          provenance_guarantees=("source-hash-bound",)),)))
    graph.register_type(NodeType("sink", "1", "sink",
        inputs=(PortSpec("model", "object", domain="architectural",
                         provenance_requirements=("source-hash-bound",)),)))
    graph.add_node(NodeInstance("a", "src", "1"))
    graph.add_node(NodeInstance("b", "sink", "1"))
    graph.connect(GraphEdge("a", "model", "b", "model"))
    with pytest.raises(ValueError, match="domain mismatch"):
        graph.validate()


def test_layout_metadata_does_not_change_semantic_fingerprint():
    graph = _graph()
    before = graph.fingerprint
    graph.metadata = {"nodes": {"source": {"position": [120, 240]}}, "viewport": {"zoom": 1.2}}
    assert graph.fingerprint == before
    assert graph.to_dict()["metadata"]["viewport"]["zoom"] == 1.2


def test_optional_inputs_may_remain_unbound():
    graph = WorkflowGraph("G-OPTIONAL")
    graph.register_type(NodeType("optional", "1", "optional.impl",
        inputs=(PortSpec("note", "string", required=False),),
        outputs=(PortSpec("ready", "boolean"),)))
    graph.add_node(NodeInstance("n", "optional", "1"))
    registry = NodeRegistry()
    registry.register(NodeImplementation("optional", "1", "optional.impl", "py312",
        lambda inputs, config: {"ready": "note" not in inputs}))
    result = GraphRuntime(graph, registry).run("RUN-OPTIONAL")
    assert result["outputs"]["n"] == {"ready": True}


def test_importer_preserves_declared_graph_inputs_and_outputs():
    envelope = {
        "contract_version": "0.1", "graph_id": "DECLARED",
        "graph_revision": "r1", "project_id": "p1",
        "nodes": [
            {"node_id": "n", "type_id": "echo", "version": "1",
             "input_values": {"value": "hello"}}
        ],
        "edges": [],
        "declared_inputs": [{"node_id": "n", "port": "value"}],
        "declared_outputs": [{"node_id": "n", "port": "result"}],
    }
    manifests = {
        ("echo", "1"): {
            "type_id": "echo", "version": "1", "implementation_ref": "echo.impl",
            "inputs": [{"name": "value", "data_type": "string"}],
            "outputs": [{"name": "result", "data_type": "string"}],
        }
    }
    graph = graph_from_envelope(envelope, manifests)
    assert graph.declared_inputs == {("n", "value")}
    assert graph.declared_outputs == {("n", "result")}
    assert len(graph.fingerprint) == 64


def test_manifest_config_schema_is_enforced():
    graph = WorkflowGraph("G-CONFIG")
    graph.register_type(NodeType(
        "configured", "1", "configured.impl",
        config_schema={
            "type": "object",
            "required": ["factor"],
            "properties": {"factor": {"type": "number", "enum": [1.0, 2.0]}},
            "additionalProperties": False,
        },
        outputs=(PortSpec("ok", "boolean"),),
    ))
    graph.add_node(NodeInstance("n", "configured", "1", config={"factor": 3.0}))
    with pytest.raises(ValueError, match="not an allowed value"):
        graph.validate()


def test_canonical_graph_api_is_exported_from_package():
    from tessera_core import GraphRuntime as ExportedRuntime
    from tessera_core import WorkflowGraph as ExportedGraph
    assert ExportedRuntime is GraphRuntime
    assert ExportedGraph is WorkflowGraph


def test_many_cardinality_accepts_multiple_producers_and_passes_ordered_values():
    graph = WorkflowGraph("G-MANY")
    graph.register_type(NodeType("source", "1", "source.impl",
        outputs=(PortSpec("value", "number"),)))
    graph.register_type(NodeType("collect", "1", "collect.impl",
        inputs=(PortSpec("values", "number", cardinality="many"),),
        outputs=(PortSpec("total", "number"),)))
    graph.add_node(NodeInstance("a", "source", "1", config={"value": 2.0}))
    graph.add_node(NodeInstance("b", "source", "1", config={"value": 3.0}))
    graph.add_node(NodeInstance("sum", "collect", "1"))
    graph.connect(GraphEdge("a", "value", "sum", "values"))
    graph.connect(GraphEdge("b", "value", "sum", "values"))
    registry = NodeRegistry()
    registry.register(NodeImplementation("source", "1", "source.impl", "py312",
        lambda inputs, config: {"value": config["value"]}))
    registry.register(NodeImplementation("collect", "1", "collect.impl", "py312",
        lambda inputs, config: {"total": sum(inputs["values"])}))
    result = GraphRuntime(graph, registry).run("RUN-MANY")
    assert result["outputs"]["sum"] == {"total": 5.0}


def test_importer_accepts_typed_envelope_and_manifest_registry_objects():
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class Port:
        name: str
        data_type: str
        unit: str | None = None

    @dataclass(frozen=True)
    class Manifest:
        type_id: str
        version: str
        implementation_ref: str
        inputs: tuple = ()
        outputs: tuple = ()

    @dataclass(frozen=True)
    class Node:
        node_id: str
        type_id: str
        version: str
        config: dict

    @dataclass(frozen=True)
    class Envelope:
        contract_version: str
        graph_id: str
        graph_revision: str
        project_id: str
        nodes: tuple
        edges: tuple
        source: dict

    class Registry:
        def resolve(self, type_id, version):
            return {
                ("source", "1"): Manifest(
                    "source", "1", "source.impl",
                    outputs=(Port("value", "number", "kN"),),
                )
            }.get((type_id, version))

    envelope = Envelope(
        "0.1", "TYPED", "r1", "p1",
        (Node("n", "source", "1", {"value": 8.0}),),
        (),
        {"editor": "dify", "workflow_id": "wf", "workflow_revision": "1",
         "imported_at": "2026-12-11T00:00:00Z"},
    )
    graph = graph_from_envelope(envelope, Registry())
    assert graph.graph_id == "TYPED"
    assert graph.nodes["n"].config["value"] == 8.0



def test_external_input_contract_rejects_unmet_provenance_and_domain():
    graph = WorkflowGraph("G-EXT-TRUST")
    graph.register_type(NodeType(
        "input", "1", "input.impl",
        inputs=(PortSpec(
            "model", "object", domain="structural",
            provenance_requirements=("source-hash-bound",),
            domain_requirements=("SI-normalized",),
        ),),
        outputs=(PortSpec("ready", "boolean"),),
    ))
    graph.add_node(NodeInstance("model", "input", "1"))
    graph.declare_external_input(ExternalInputContract(
        "model", "model", "project://model",
        domain="architectural",
        provenance_guarantees=(),
        domain_guarantees=(),
    ))
    with pytest.raises(ValueError, match="domain mismatch"):
        graph.validate()

    graph.external_input_contracts[("model", "model")] = ExternalInputContract(
        "model", "model", "project://model",
        domain="structural",
        provenance_guarantees=(),
        domain_guarantees=("SI-normalized",),
    )
    with pytest.raises(ValueError, match="provenance requirements"):
        graph.validate()


def test_external_source_identity_participates_in_shared_workflow_cache_key():
    from tessera_core.workflow import WorkflowEngine

    calls = []
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "input", "1", "input.impl", "py312",
        lambda inputs, config: (calls.append(inputs["model"]) or {"result": inputs["model"]}),
    ))

    def make_graph(source_ref):
        graph = WorkflowGraph("G-CACHE-IDENTITY")
        graph.register_type(NodeType(
            "input", "1", "input.impl",
            inputs=(PortSpec("model", "object", domain="structural"),),
            outputs=(PortSpec("result", "object", domain="structural"),),
        ))
        graph.add_node(NodeInstance("model", "input", "1"))
        graph.declare_external_input(ExternalInputContract(
            "model", "model", source_ref, domain="structural",
        ))
        return graph

    shared_cache = {}
    first_engine = WorkflowEngine()
    first_engine.cache = shared_cache
    first = GraphRuntime(make_graph("project://revision-A/model"), registry, first_engine)
    first.run("RUN-CACHE-A", external_inputs={"model": {"model": {"hash": "same"}}})

    second_engine = WorkflowEngine()
    second_engine.cache = shared_cache
    second = GraphRuntime(make_graph("project://revision-B/model"), registry, second_engine)
    second.run("RUN-CACHE-B", external_inputs={"model": {"model": {"hash": "same"}}})

    assert len(calls) == 2
    assert len(shared_cache) == 2


def test_output_ownership_blocks_downstream_mutation_and_caller_corruption():
    from tessera_core.workflow import TaskDef, WorkflowEngine, stable_hash
    engine = WorkflowEngine()
    engine.add_task(TaskDef("up", "up", "1", "py", {}, lambda ctx: {"nested": {"items": [1]}}))
    def mutate(ctx):
        ctx["upstream"]["up"]["nested"]["items"].append(99)
        return {"seen": list(ctx["upstream"]["up"]["nested"]["items"])}
    engine.add_task(TaskDef("down", "down", "1", "py", {}, mutate))
    engine.depends_on("up", "down")
    engine.run("OWNERSHIP-1")
    fp = engine.tasks["up"].output_fp
    assert engine.tasks["up"].output == {"nested": {"items": [1]}}
    assert stable_hash(engine.tasks["up"].output) == fp
    engine.tasks["up"].output["nested"]["items"].append(7)
    engine.run("OWNERSHIP-2")
    assert engine.tasks["up"].output == {"nested": {"items": [1]}}
    assert engine.tasks["up"].output_fp == fp


def test_cache_corruption_is_not_accepted_as_a_valid_hit():
    from tessera_core.workflow import TaskDef, WorkflowEngine
    cache = {}
    calls = []
    def handler(ctx):
        calls.append(1)
        return {"items": [1, 2]}
    first = WorkflowEngine()
    first.cache = cache
    first.add_task(TaskDef("a", "op", "1", "py", {}, handler))
    first.run("CACHE-1")
    cache_key = next(iter(cache))
    cache[cache_key][0]["items"].append(999)
    second = WorkflowEngine()
    second.cache = cache
    second.add_task(TaskDef("a", "op", "1", "py", {}, handler))
    second.run("CACHE-2")
    assert second.tasks["a"].output == {"items": [1, 2]}
    assert calls == [1, 1]


def test_domain_validation_rejects_missing_source_and_external_domains():
    graph = WorkflowGraph("G-DOMAIN-MISSING")
    graph.register_type(NodeType("src", "1", "src.impl", outputs=(PortSpec("model", "object"),)))
    graph.register_type(NodeType("sink", "1", "sink.impl", inputs=(PortSpec("model", "object", domain="structural"),)))
    graph.add_node(NodeInstance("a", "src", "1"))
    graph.add_node(NodeInstance("b", "sink", "1"))
    graph.connect(GraphEdge("a", "model", "b", "model"))
    with pytest.raises(ValueError, match="domain mismatch"):
        graph.validate()
    external = WorkflowGraph("G-EXT-DOMAIN-MISSING")
    external.register_type(NodeType("input", "1", "input.impl",
        inputs=(PortSpec("model", "object", domain="structural"),), outputs=(PortSpec("ok", "boolean"),)))
    external.add_node(NodeInstance("n", "input", "1"))
    external.declare_external_input(ExternalInputContract("n", "model", "project://model"))
    with pytest.raises(ValueError, match="domain mismatch"):
        external.validate()


@pytest.mark.parametrize("field,bad", [
    ("graph_id", None), ("graph_id", 12), ("project_id", 12),
    ("graph_revision", None), ("contract_version", 1),
])
def test_importer_rejects_malformed_identity_fields_without_coercion(field, bad):
    envelope = {"contract_version": "0.1", "graph_id": "G", "graph_revision": "r1",
        "project_id": "p1", "nodes": [{"node_id": "n", "type_id": "x", "version": "1"}], "edges": []}
    envelope[field] = bad
    manifest = {("x", "1"): {"type_id": "x", "version": "1", "implementation_ref": "x.impl"}}
    with pytest.raises((TypeError, ValueError)):
        graph_from_envelope(envelope, manifest)


def test_importer_requires_explicit_nonempty_implementation_reference():
    envelope = {"contract_version": "0.1", "graph_id": "G", "graph_revision": "r1",
        "project_id": "p1", "nodes": [{"node_id": "n", "type_id": "x", "version": "1"}], "edges": []}
    for manifest in (
        {"type_id": "x", "version": "1"},
        {"type_id": "x", "version": "1", "implementation_ref": None},
        {"type_id": "x", "version": "1", "implementation_ref": 42},
    ):
        with pytest.raises((TypeError, ValueError), match="implementation_ref"):
            graph_from_envelope(envelope, {("x", "1"): manifest})
