import pytest
from dataclasses import replace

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


def _runtime_without_cal(graph, registry, engine=None):
    """Explicitly exempt legacy unit-test graphs from CAL admission."""
    for key, manifest in list(graph.node_types.items()):
        graph.node_types[key] = replace(manifest, cal_policy="exempt")
    return GraphRuntime(graph, registry, engine)


def test_runtime_uses_a_frozen_graph_snapshot_and_fingerprint():
    graph = _graph()
    runtime = _runtime_without_cal(graph, _registry())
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
    result = _runtime_without_cal(_graph(), _registry()).run("RUN-ONLY-ENGINE")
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
    runtime = _runtime_without_cal(graph, registry)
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
    result = _runtime_without_cal(graph, _registry()).run("RUN-IMPORTED", revision_id="rev-1")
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
    result = _runtime_without_cal(graph, registry).run("RUN-OPTIONAL")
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
    result = _runtime_without_cal(graph, registry).run("RUN-MANY")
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
    first = _runtime_without_cal(make_graph("project://revision-A/model"), registry, first_engine)
    first.run("RUN-CACHE-A", external_inputs={"model": {"model": {"hash": "same"}}})

    second_engine = WorkflowEngine()
    second_engine.cache = shared_cache
    second = _runtime_without_cal(make_graph("project://revision-B/model"), registry, second_engine)
    second.run("RUN-CACHE-B", external_inputs={"model": {"model": {"hash": "same"}}})

    assert len(calls) == 2
    assert len(shared_cache) == 2


def _required_cal_graph(handler_calls):
    graph = WorkflowGraph("G-CAL-RUNTIME", project_id="P-CAL", graph_revision="R-1")
    graph.register_type(NodeType(
        "compute", "1", "compute.impl",
        outputs=(PortSpec("result", "number"),),
        execution_class="pure",
        determinism_policy="deterministic",
        required_capabilities=("math.basic",),
        cal_policy="required",
    ))
    graph.add_node(NodeInstance("compute", "compute", "1"))
    registry = NodeRegistry(capabilities={"math.basic"})
    registry.register(NodeImplementation(
        "compute", "1", "compute.impl", "py312",
        lambda inputs, config: (handler_calls.append("called") or {"result": 3.0}),
    ))
    return graph, registry


def test_manifest_policy_values_are_closed_sets():
    with pytest.raises(ValueError, match="Unsupported execution class"):
        NodeType("x", "1", "x.impl", execution_class="shell")
    with pytest.raises(ValueError, match="Unsupported determinism policy"):
        NodeType("x", "1", "x.impl", determinism_policy="maybe")
    with pytest.raises(ValueError, match="Unsupported CAL policy"):
        NodeType("x", "1", "x.impl", cal_policy="bypass")
    with pytest.raises(ValueError, match="required integer input port named 'seed'"):
        NodeType("random", "1", "random.impl", determinism_policy="seeded")
    NodeType(
        "random", "1", "random.impl",
        inputs=(PortSpec("seed", "integer"),),
        determinism_policy="seeded",
    )


def test_registry_enforces_execution_class_capabilities_and_determinism():
    for manifest, registry, message in [
        (NodeType("x", "1", "x.impl", execution_class="solver"),
         NodeRegistry(), "Execution class"),
        (NodeType("x", "1", "x.impl", required_capabilities=("solver.run",)),
         NodeRegistry(), "capabilities"),
        (NodeType("x", "1", "x.impl", determinism_policy="nondeterministic"),
         NodeRegistry(), "Determinism policy"),
    ]:
        registry.register(NodeImplementation("x", "1", "x.impl", "py312", lambda i, c: {}))
        with pytest.raises(PermissionError, match=message):
            registry.resolve(manifest)


def test_required_cal_policy_blocks_before_any_node_execution():
    calls = []
    graph, registry = _required_cal_graph(calls)
    result = GraphRuntime(graph, registry).run("RUN-CAL-MISSING", revision_id="R-1")
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_reason"] == "CAL_GATE_REQUIRED"
    assert result["solver_or_node_execution_started"] is False
    assert calls == []


def test_cal_admission_binding_mismatch_blocks_before_execution():
    calls = []
    graph, registry = _required_cal_graph(calls)

    class BadAdmission:
        def admit_graph(self, *, binding, binding_hash):
            return {
                "status": "ADMITTED", "run_id": binding["run_id"],
                "graph_fingerprint": binding["graph_fingerprint"],
                "cal_admission_id": "ADMISSION-1",
                "cal_binding_hash": "0" * 64,
            }

        def verify_graph(self, **kwargs):
            raise AssertionError("verification cannot follow a rejected admission")

    result = GraphRuntime(graph, registry, cal_gate=BadAdmission()).run("RUN-CAL-BAD", revision_id="R-1")
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_reason"] == "CAL_ADMISSION_BINDING_MISMATCH"
    assert result["solver_or_node_execution_started"] is False
    assert calls == []


def test_cal_pass_requires_binding_matched_ledger_closure():
    calls = []
    graph, registry = _required_cal_graph(calls)

    class PassingGate:
        def admit_graph(self, *, binding, binding_hash):
            return {
                "status": "ADMITTED", "run_id": binding["run_id"],
                "graph_fingerprint": binding["graph_fingerprint"],
                "cal_admission_id": "ADMISSION-2",
                "cal_binding_hash": binding_hash,
            }

        def verify_graph(self, *, admission, binding, execution):
            return {
                "status": "VERIFIED", "cal_verdict": "PASS",
                "cal_closure_valid": True, "cal_ledger_valid": True,
                "run_id": execution["run_id"],
                "graph_fingerprint": execution["graph_fingerprint"],
                "cal_binding_hash": admission["cal_binding_hash"],
                "cal_admission_id": admission["cal_admission_id"],
                "outputs_hash": execution["outputs_hash"],
            }

    result = GraphRuntime(graph, registry, cal_gate=PassingGate()).run("RUN-CAL-PASS", revision_id="R-1")
    assert calls == ["called"]
    assert result["cal_verdict"] == "PASS"
    assert result["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert result["cal_admission"]["cal_admission_id"] == "ADMISSION-2"


def test_cal_verification_failure_blocks_release_after_execution():
    calls = []
    graph, registry = _required_cal_graph(calls)

    class BrokenClosureGate:
        def admit_graph(self, *, binding, binding_hash):
            return {
                "status": "ADMITTED", "run_id": binding["run_id"],
                "graph_fingerprint": binding["graph_fingerprint"],
                "cal_admission_id": "ADMISSION-3",
                "cal_binding_hash": binding_hash,
            }

        def verify_graph(self, *, admission, binding, execution):
            return {
                "status": "VERIFIED", "cal_verdict": "PASS",
                "cal_closure_valid": False, "cal_ledger_valid": True,
                "run_id": execution["run_id"],
                "graph_fingerprint": execution["graph_fingerprint"],
                "cal_binding_hash": admission["cal_binding_hash"],
            }

    result = GraphRuntime(graph, registry, cal_gate=BrokenClosureGate()).run("RUN-CAL-CLOSURE", revision_id="R-1")
    assert calls == ["called"]
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["release_status"] == "BLOCKED"


def test_failed_node_execution_cannot_be_overridden_by_cal_pass():
    graph = WorkflowGraph("G-CAL-FAILED")
    graph.register_type(NodeType(
        "compute", "1", "compute.impl",
        outputs=(PortSpec("result", "number"),), cal_policy="required",
    ))
    graph.add_node(NodeInstance("compute", "compute", "1"))
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "compute", "1", "compute.impl", "py312",
        lambda inputs, config: (_ for _ in ()).throw(RuntimeError("solver failed")),
    ))

    class OverPermissiveGate:
        def admit_graph(self, *, binding, binding_hash):
            return {
                "status": "ADMITTED", "run_id": binding["run_id"],
                "graph_fingerprint": binding["graph_fingerprint"],
                "cal_admission_id": "ADMISSION-FAILED",
                "cal_binding_hash": binding_hash,
            }

        def verify_graph(self, *, admission, binding, execution):
            return {
                "status": "VERIFIED", "cal_verdict": "PASS",
                "cal_closure_valid": True, "cal_ledger_valid": True,
                "run_id": execution["run_id"],
                "graph_fingerprint": execution["graph_fingerprint"],
                "cal_binding_hash": admission["cal_binding_hash"],
                "cal_admission_id": admission["cal_admission_id"],
                "outputs_hash": execution["outputs_hash"],
            }

    result = GraphRuntime(graph, registry, cal_gate=OverPermissiveGate()).run("RUN-CAL-FAILED")
    assert result["task_states"]["compute"] == "FAILED"
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["release_status"] == "BLOCKED"


def test_run_cache_scope_does_not_reuse_outputs_across_runs():
    calls = []
    graph = WorkflowGraph("G-RUN-CACHE")
    graph.register_type(NodeType(
        "counter", "1", "counter.impl",
        outputs=(PortSpec("value", "integer"),),
        cal_policy="exempt",
    ))
    graph.add_node(NodeInstance("counter", "counter", "1"))
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "counter", "1", "counter.impl", "py312",
        lambda inputs, config: (calls.append("executed") or {"value": len(calls)}),
        cache_scope="run",
    ))
    runtime = GraphRuntime(graph, registry)
    first = runtime.run("RUN-A")
    second = runtime.run("RUN-B")
    assert first["outputs"]["counter"]["value"] == 1
    assert second["outputs"]["counter"]["value"] == 2
    assert calls == ["executed", "executed"]


def test_shared_cache_scope_reuses_identical_deterministic_outputs():
    calls = []
    graph = WorkflowGraph("G-SHARED-CACHE")
    graph.register_type(NodeType(
        "counter", "1", "counter.impl",
        outputs=(PortSpec("value", "integer"),),
        cal_policy="exempt",
    ))
    graph.add_node(NodeInstance("counter", "counter", "1"))
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "counter", "1", "counter.impl", "py312",
        lambda inputs, config: (calls.append("executed") or {"value": 7}),
        cache_scope="shared",
    ))
    runtime = GraphRuntime(graph, registry)
    runtime.run("RUN-A")
    runtime.run("RUN-B")
    assert calls == ["executed"]


def test_graph_revision_mismatch_blocks_before_execution():
    calls = []
    graph = WorkflowGraph("G-REVISION", project_id="P-1", graph_revision="REV-2")
    graph.register_type(NodeType(
        "counter", "1", "counter.impl",
        outputs=(PortSpec("value", "integer"),),
        cal_policy="exempt",
    ))
    graph.add_node(NodeInstance("counter", "counter", "1"))
    registry = NodeRegistry()
    registry.register(NodeImplementation(
        "counter", "1", "counter.impl", "py312",
        lambda inputs, config: (calls.append("executed") or {"value": 1}),
    ))
    result = GraphRuntime(graph, registry).run("RUN-1", revision_id="REV-1")
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_reason"] == "GRAPH_REVISION_MISMATCH"
    assert result["solver_or_node_execution_started"] is False
    assert calls == []


def test_node_implementation_rejects_unknown_cache_scope():
    with pytest.raises(ValueError, match="Unsupported cache scope"):
        NodeImplementation(
            "x", "1", "x.impl", "py312", lambda inputs, config: {},
            cache_scope="unbounded",
        )


def test_nondeterministic_implementation_requires_run_scoped_cache():
    graph = WorkflowGraph("G-NONDETERMINISTIC")
    graph.register_type(NodeType(
        "sample", "1", "sample.impl",
        outputs=(PortSpec("value", "number"),),
        determinism_policy="nondeterministic",
        cal_policy="exempt",
    ))
    graph.add_node(NodeInstance("sample", "sample", "1"))
    registry = NodeRegistry(
        allowed_determinism_policies={"nondeterministic"},
    )
    registry.register(NodeImplementation(
        "sample", "1", "sample.impl", "py312",
        lambda inputs, config: {"value": 0.5},
        cache_scope="shared",
    ))
    with pytest.raises(PermissionError, match="run-scoped caching"):
        GraphRuntime(graph, registry)


def test_runtime_rejects_blank_run_identity():
    runtime = _runtime_without_cal(_graph(), _registry())
    with pytest.raises(ValueError, match="run_id"):
        runtime.run(" ")


def test_physical_dimension_mismatch_is_rejected_even_when_data_type_matches():
    graph = WorkflowGraph("G-DIMENSION")
    graph.register_type(NodeType(
        "force-source", "1", "force.impl",
        outputs=(PortSpec("value", "number", unit="kN", dimension="force"),),
    ))
    graph.register_type(NodeType(
        "length-sink", "1", "length.impl",
        inputs=(PortSpec("value", "number", unit="m", dimension="length"),),
    ))
    graph.add_node(NodeInstance("source", "force-source", "1"))
    graph.add_node(NodeInstance("sink", "length-sink", "1"))
    graph.connect(GraphEdge("source", "value", "sink", "value"))
    with pytest.raises(ValueError, match="physical dimension mismatch"):
        graph.validate()


def test_same_dimension_different_units_require_explicit_conversion_node():
    graph = WorkflowGraph("G-UNIT-CONVERSION")
    graph.register_type(NodeType(
        "millimetre-source", "1", "source.impl",
        outputs=(PortSpec("length", "number", unit="mm", dimension="length"),),
    ))
    graph.register_type(NodeType(
        "metre-sink", "1", "sink.impl",
        inputs=(PortSpec("length", "number", unit="m", dimension="length"),),
    ))
    graph.add_node(NodeInstance("source", "millimetre-source", "1"))
    graph.add_node(NodeInstance("sink", "metre-sink", "1"))
    graph.connect(GraphEdge("source", "length", "sink", "length"))
    with pytest.raises(ValueError, match="insert an explicit conversion node"):
        graph.validate()


def test_explicit_conversion_node_bridges_units_and_is_part_of_graph_fingerprint():
    graph = WorkflowGraph("G-EXPLICIT-CONVERSION")
    graph.register_type(NodeType(
        "millimetre-source", "1", "source.impl",
        outputs=(PortSpec("length", "number", unit="mm", dimension="length"),),
    ))
    graph.register_type(NodeType(
        "mm-to-m", "1", "convert.length.mm-to-m",
        inputs=(PortSpec("value_mm", "number", unit="mm", dimension="length"),),
        outputs=(PortSpec("value_m", "number", unit="m", dimension="length"),),
    ))
    graph.register_type(NodeType(
        "metre-sink", "1", "sink.impl",
        inputs=(PortSpec("length", "number", unit="m", dimension="length"),),
    ))
    graph.add_node(NodeInstance("source", "millimetre-source", "1"))
    graph.add_node(NodeInstance("convert", "mm-to-m", "1"))
    graph.add_node(NodeInstance("sink", "metre-sink", "1"))
    graph.connect(GraphEdge("source", "length", "convert", "value_mm"))
    graph.connect(GraphEdge("convert", "value_m", "sink", "length"))
    graph.validate()
    fingerprint = graph.fingerprint
    graph.node_types[("mm-to-m", "1")] = replace(
        graph.node_types[("mm-to-m", "1")],
        outputs=(PortSpec("value_m", "number", unit="cm", dimension="length"),),
    )
    graph.node_types[("metre-sink", "1")] = replace(
        graph.node_types[("metre-sink", "1")],
        inputs=(PortSpec("length", "number", unit="cm", dimension="length"),),
    )
    assert graph.fingerprint != fingerprint
    assert graph.validate() == ["source", "convert", "sink"]


def test_coordinate_system_mismatch_requires_explicit_transformation_node():
    graph = WorkflowGraph("G-COORDINATES")
    graph.register_type(NodeType(
        "local-source", "1", "local.impl",
        outputs=(PortSpec(
            "vector", "array", unit="m", dimension="length",
            coordinate_system="member-local",
        ),),
    ))
    graph.register_type(NodeType(
        "global-sink", "1", "global.impl",
        inputs=(PortSpec(
            "vector", "array", unit="m", dimension="length",
            coordinate_system="global",
        ),),
    ))
    graph.add_node(NodeInstance("source", "local-source", "1"))
    graph.add_node(NodeInstance("sink", "global-sink", "1"))
    graph.connect(GraphEdge("source", "vector", "sink", "vector"))
    with pytest.raises(ValueError, match="coordinate system mismatch"):
        graph.validate()


def test_schema_identifier_mismatch_is_rejected():
    graph = WorkflowGraph("G-SCHEMA-ID")
    graph.register_type(NodeType(
        "source", "1", "source.impl",
        outputs=(PortSpec("model", "object", schema_id="structural.model"),),
    ))
    graph.register_type(NodeType(
        "sink", "1", "sink.impl",
        inputs=(PortSpec("model", "object", schema_id="mechanical.model"),),
    ))
    graph.add_node(NodeInstance("source", "source", "1"))
    graph.add_node(NodeInstance("sink", "sink", "1"))
    graph.connect(GraphEdge("source", "model", "sink", "model"))
    with pytest.raises(ValueError, match="schema identifier mismatch"):
        graph.validate()


def test_port_physical_metadata_is_included_in_canonical_snapshot_and_fingerprint():
    graph = WorkflowGraph("G-PORT-METADATA")
    graph.register_type(NodeType(
        "source", "1", "source.impl",
        outputs=(PortSpec(
            "displacement", "number", unit="mm", dimension="length",
            coordinate_system="global", schema_id="structural.displacement",
        ),),
    ))
    graph.add_node(NodeInstance("source", "source", "1"))
    serialized = graph.to_dict()["node_types"][0]["outputs"][0]
    assert serialized["unit"] == "mm"
    assert serialized["dimension"] == "length"
    assert serialized["coordinate_system"] == "global"
    assert serialized["schema_id"] == "structural.displacement"
    before = graph.fingerprint
    graph.node_types[("source", "1")] = replace(
        graph.node_types[("source", "1")],
        outputs=(PortSpec(
            "displacement", "number", unit="mm", dimension="length",
            coordinate_system="member-local", schema_id="structural.displacement",
        ),),
    )
    assert graph.fingerprint != before


def test_legacy_unit_ports_remain_compatible_during_contract_migration():
    graph = WorkflowGraph("G-LEGACY-PORTS")
    graph.register_type(NodeType(
        "source", "1", "source.impl",
        outputs=(PortSpec("load", "number", "kN"),),
    ))
    graph.register_type(NodeType(
        "sink", "1", "sink.impl",
        inputs=(PortSpec("load", "number", "kN"),),
    ))
    graph.add_node(NodeInstance("source", "source", "1"))
    graph.add_node(NodeInstance("sink", "sink", "1"))
    graph.connect(GraphEdge("source", "load", "sink", "load"))
    assert graph.validate() == ["source", "sink"]


def test_importer_preserves_schema_dimension_and_coordinate_port_metadata():
    envelope = {
        "contract_version": "0.1", "graph_id": "PORT-METADATA-IMPORT",
        "graph_revision": "r1", "project_id": "p1",
        "nodes": [{"node_id": "n", "type_id": "source", "version": "1"}],
        "edges": [],
    }
    manifests = {
        ("source", "1"): {
            "type_id": "source", "version": "1", "implementation_ref": "source.impl",
            "outputs": [{
                "name": "displacement", "data_type": "number",
                "unit": "mm", "dimension": "length",
                "coordinate_system": "global",
                "schema_id": "structural.displacement",
            }],
        }
    }
    graph = graph_from_envelope(envelope, manifests)
    port = graph.node_types[("source", "1")].outputs[0]
    assert port.unit == "mm"
    assert port.dimension == "length"
    assert port.coordinate_system == "global"
    assert port.schema_id == "structural.displacement"
    serialized = graph.to_dict()["node_types"][0]["outputs"][0]
    assert serialized["dimension"] == "length"
    assert serialized["coordinate_system"] == "global"
    assert serialized["schema_id"] == "structural.displacement"


def test_external_input_must_match_declared_unit_dimension_and_coordinate_frame():
    graph = WorkflowGraph("G-EXTERNAL-PHYSICAL")
    graph.register_type(NodeType(
        "input", "1", "input.impl",
        inputs=(PortSpec(
            "displacement", "number", unit="mm", dimension="length",
            coordinate_system="global", schema_id="structural.displacement",
        ),),
        outputs=(PortSpec("ready", "boolean"),),
    ))
    graph.add_node(NodeInstance("n", "input", "1"))
    graph.declare_external_input(ExternalInputContract(
        "n", "displacement", "project://revision/model/displacement",
        unit="m", dimension="length", coordinate_system="global",
        schema_id="structural.displacement",
    ))
    with pytest.raises(ValueError, match="External input unit mismatch"):
        graph.validate()

    graph.external_input_contracts[("n", "displacement")] = ExternalInputContract(
        "n", "displacement", "project://revision/model/displacement",
        unit="mm", dimension="force", coordinate_system="global",
        schema_id="structural.displacement",
    )
    with pytest.raises(ValueError, match="External input dimension mismatch"):
        graph.validate()


def test_external_input_physical_metadata_is_serialized_and_imported():
    graph = WorkflowGraph("G-EXTERNAL-METADATA")
    graph.register_type(NodeType(
        "input", "1", "input.impl",
        inputs=(PortSpec(
            "load", "number", unit="kN", dimension="force",
            coordinate_system="global", schema_id="structural.load",
        ),),
        outputs=(PortSpec("ready", "boolean"),),
    ))
    graph.add_node(NodeInstance("n", "input", "1"))
    graph.declare_external_input(ExternalInputContract(
        "n", "load", "project://revision/load",
        unit="kN", dimension="force", coordinate_system="global",
        schema_id="structural.load",
    ))
    data = graph.to_dict()["external_input_contracts"][0]
    assert data["unit"] == "kN"
    assert data["dimension"] == "force"
    assert data["coordinate_system"] == "global"
    assert data["schema_id"] == "structural.load"

    envelope = {
        "contract_version": "0.1", "graph_id": "EXT-IMPORT",
        "graph_revision": "r1", "project_id": "p1",
        "nodes": [{"node_id": "n", "type_id": "input", "version": "1"}],
        "edges": [],
        "external_input_contracts": [{
            "node_id": "n", "port": "load", "source_ref": "project://revision/load",
            "unit": "kN", "dimension": "force", "coordinate_system": "global",
            "schema_id": "structural.load",
        }],
    }
    manifests = {
        ("input", "1"): {
            "type_id": "input", "version": "1", "implementation_ref": "input.impl",
            "inputs": [{
                "name": "load", "data_type": "number", "unit": "kN",
                "dimension": "force", "coordinate_system": "global",
                "schema_id": "structural.load",
            }],
            "outputs": [{"name": "ready", "data_type": "boolean"}],
        }
    }
    imported = graph_from_envelope(envelope, manifests)
    imported.validate()
    contract = imported.external_input_contracts[("n", "load")]
    assert contract.unit == "kN"
    assert contract.dimension == "force"
