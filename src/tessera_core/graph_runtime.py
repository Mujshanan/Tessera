"""The sole Tessera graph executor: compile the canonical graph to WorkflowEngine."""
from __future__ import annotations

from dataclasses import dataclass
import math
from collections.abc import Mapping
from typing import Any, Callable

from tessera_core.graph_contract import NodeType, WorkflowGraph, _check_port_value, _freeze_json, _thaw_json
from tessera_core.workflow import TaskDef, WorkflowEngine

NodeHandler = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]


def _validate_value(value: Any, data_type: str, label: str) -> None:
    from tessera_core.graph_contract import _check_value
    try:
        _check_value(value, data_type, label)
    except ValueError as exc:
        raise TypeError(str(exc)) from exc


def _validate_port_value(value: Any, port: Any, label: str) -> None:
    try:
        _check_port_value(value, port, label)
    except ValueError as exc:
        raise TypeError(str(exc)) from exc


@dataclass(frozen=True, slots=True)
class NodeImplementation:
    type_id: str
    version: str
    implementation_ref: str
    environment: str
    handler: NodeHandler
    cache_scope: str = "shared"

    def __post_init__(self) -> None:
        for name in ("type_id", "version", "implementation_ref", "environment", "cache_scope"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not callable(self.handler):
            raise TypeError("handler must be callable")


class NodeRegistry:
    """Explicit allowlist of executable implementations; never loads graph-supplied code."""
    def __init__(self) -> None:
        self._implementations: dict[tuple[str, str], NodeImplementation] = {}

    def register(self, implementation: NodeImplementation) -> None:
        key = (implementation.type_id, implementation.version)
        if key in self._implementations:
            raise ValueError(f"Implementation already registered: {key}")
        self._implementations[key] = implementation

    def resolve(self, node_type: NodeType) -> NodeImplementation:
        key = (node_type.type_id, node_type.version)
        implementation = self._implementations.get(key)
        if implementation is None:
            raise LookupError(f"No registered implementation for {key}")
        if node_type.lifecycle_status != "active":
            raise LookupError(f"Node type is not active: {key} ({node_type.lifecycle_status})")
        if implementation.implementation_ref != node_type.implementation_ref:
            raise ValueError(
                f"Implementation reference mismatch for {key}: "
                f"graph={node_type.implementation_ref!r}, registry={implementation.implementation_ref!r}"
            )
        return implementation


class GraphRuntime:
    """Compiled, snapshot-isolated graph runtime backed by the existing WorkflowEngine."""
    def __init__(self, graph: WorkflowGraph, registry: NodeRegistry,
                 engine: WorkflowEngine | None = None) -> None:
        self._graph = graph.snapshot()
        self.registry = registry
        self.engine = engine or WorkflowEngine()
        self._compiled_fingerprint = self._graph.fingerprint
        self._compile()

    def _compile(self) -> None:
        order = self._graph.validate()
        definitions = {
            node_id: self._graph.node_types[
                (self._graph.nodes[node_id].type_id, self._graph.nodes[node_id].type_version)
            ]
            for node_id in order
        }
        implementations = {
            node_id: self.registry.resolve(definitions[node_id]) for node_id in order
        }
        incoming: dict[str, list[Any]] = {node_id: [] for node_id in order}
        external_by_node: dict[str, dict[str, Any]] = {node_id: {} for node_id in order}
        for edge in self._graph.edges:
            incoming[edge.target_node].append(edge)
        for (node_id, port), contract in self._graph.external_input_contracts.items():
            external_by_node[node_id][port] = contract

        for node_id in order:
            node = self._graph.nodes[node_id]
            definition = definitions[node_id]
            implementation = implementations[node_id]
            input_specs = {port.name: port for port in definition.inputs}
            output_specs = {port.name: port for port in definition.outputs}
            edges = tuple(incoming[node_id])
            external_contracts = dict(external_by_node[node_id])

            def invoke(context, *, _node=node, _impl=implementation,
                       _inputs=input_specs, _outputs=output_specs,
                       _edges=edges, _external=external_contracts):
                bound = _thaw_json(_node.input_values)
                supplied_external = context["inputs"].get("external_inputs", {})
                node_external = supplied_external.get(_node.node_id, {})
                if set(node_external) != set(_external):
                    missing = set(_external) - set(node_external)
                    extra = set(node_external) - set(_external)
                    raise ValueError(f"External input mismatch for {_node.node_id}; "
                                     f"missing={sorted(missing)}, extra={sorted(extra)}")
                bound.update(node_external)
                for edge in _edges:
                    source_output = context["upstream"][edge.source_node]
                    if not isinstance(source_output, dict) or edge.source_port not in source_output:
                        raise ValueError(f"Upstream output missing: {edge.source_node}.{edge.source_port}")
                    if _inputs[edge.target_port].cardinality == "many":
                        bound.setdefault(edge.target_port, []).append(source_output[edge.source_port])
                    else:
                        bound[edge.target_port] = source_output[edge.source_port]
                missing = {name for name, spec in _inputs.items() if spec.required and name not in bound}
                unknown = set(bound) - set(_inputs)
                if missing or unknown:
                    raise ValueError(f"Resolved input mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}")
                for name, value in bound.items():
                    _validate_port_value(value, _inputs[name], f"input {name}")
                result = _impl.handler(bound, _thaw_json(_node.config))
                if not isinstance(result, dict) or set(result) != set(_outputs):
                    received = sorted(result) if isinstance(result, dict) else type(result).__name__
                    raise ValueError(f"{_node.node_id}: output keys must be exactly {sorted(_outputs)}; received {received}")
                for name, value in result.items():
                    _validate_port_value(value, _outputs[name], f"output {_node.node_id}.{name}")
                return result

            self.engine.add_task(TaskDef(
                task_id=node_id,
                operation=definition.type_id,
                version=definition.version,
                environment=(f"{implementation.environment}|implementation:{implementation.implementation_ref}"
                             f"|cache_scope:{implementation.cache_scope}"
                             f"|graph_contract:{self._compiled_fingerprint}"),
                static_inputs={
                    "node_config": _thaw_json(node.config),
                    "literal_inputs": _thaw_json(node.input_values),
                    "external_inputs": {},
                },
                handler=invoke,
            ))
        for edge in self._graph.edges:
            self.engine.depends_on(edge.source_node, edge.target_node)

    def run(self, run_id: str, revision_id: str | None = None, *,
            external_inputs: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
        frozen_external = _freeze_json(external_inputs or {}, "external_inputs")
        supplied = _thaw_json(frozen_external)
        if not isinstance(supplied, dict) or any(not isinstance(values, dict) for values in supplied.values()):
            raise TypeError("external_inputs must map node IDs to input-port objects")
        expected: dict[str, set[str]] = {}
        for node_id, port in self._graph.external_input_contracts:
            expected.setdefault(node_id, set()).add(port)
        if set(supplied) != set(expected):
            raise ValueError(f"External input nodes mismatch; expected={sorted(expected)}, received={sorted(supplied)}")
        for node_id, ports in expected.items():
            if set(supplied[node_id]) != ports:
                raise ValueError(f"External input ports mismatch for {node_id}; expected={sorted(ports)}, received={sorted(supplied[node_id])}")
            specs = {port.name: port for port in self._graph._ports(node_id).inputs}
            for port, value in supplied[node_id].items():
                _validate_port_value(value, specs[port], f"external input {node_id}.{port}")
        for node_id, task in self.engine.tasks.items():
            task.static_inputs["external_inputs"] = {node_id: supplied.get(node_id, {})}
        states = self.engine.run(run_id, revision_id=revision_id)
        outputs = {
            node_id: self.engine.tasks[node_id].output
            for node_id in self._graph.nodes
            if self.engine.tasks[node_id].state == "SUCCEEDED"
        }
        return {
            "run_id": run_id,
            "revision_id": revision_id,
            "graph_fingerprint": self._compiled_fingerprint,
            "task_states": states,
            "outputs": outputs,
        }
