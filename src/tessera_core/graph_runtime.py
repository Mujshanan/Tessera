"""Compile validated Tessera workflow graphs into the existing WorkflowEngine.

Only explicitly registered implementations can execute. Graph data never supplies
Python source, import paths, shell commands or dynamically loaded callables.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable

from tessera_core.graph_contract import NodeType, WorkflowGraph
from tessera_core.workflow import TaskDef, WorkflowEngine

NodeHandler = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
_PRIMITIVES = {"number", "string", "boolean", "object", "array"}


def _validate_value(value: Any, data_type: str, label: str) -> None:
    if data_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise TypeError(f"{label}: expected finite number")
    elif data_type == "string":
        if not isinstance(value, str):
            raise TypeError(f"{label}: expected string")
    elif data_type == "boolean":
        if not isinstance(value, bool):
            raise TypeError(f"{label}: expected boolean")
    elif data_type == "object":
        if not isinstance(value, dict):
            raise TypeError(f"{label}: expected object")
    elif data_type == "array":
        if not isinstance(value, list):
            raise TypeError(f"{label}: expected array")


@dataclass(frozen=True)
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
    """Explicit allowlist of executable node implementations."""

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
        if implementation.implementation_ref != node_type.implementation_ref:
            raise ValueError(
                f"Implementation reference mismatch for {key}: "
                f"graph={node_type.implementation_ref!r}, "
                f"registry={implementation.implementation_ref!r}"
            )
        return implementation


class GraphRuntime:
    """A compiled graph bound to one explicit implementation registry."""

    def __init__(self, graph: WorkflowGraph, registry: NodeRegistry,
                 engine: WorkflowEngine | None = None) -> None:
        self.graph = graph
        self.registry = registry
        self.engine = engine or WorkflowEngine()
        self._compile()

    def _compile(self) -> None:
        order = self.graph.validate()
        definitions = {
            node_id: self.graph.node_types[
                (self.graph.nodes[node_id].type_id, self.graph.nodes[node_id].type_version)
            ]
            for node_id in order
        }
        implementations = {
            node_id: self.registry.resolve(definitions[node_id]) for node_id in order
        }
        incoming: dict[str, list[Any]] = {node_id: [] for node_id in order}
        for edge in self.graph.edges:
            incoming[edge.target_node].append(edge)

        for node_id in order:
            node = self.graph.nodes[node_id]
            definition = definitions[node_id]
            implementation = implementations[node_id]
            input_specs = {port.name: port for port in definition.inputs}
            output_specs = {port.name: port for port in definition.outputs}
            edges = tuple(incoming[node_id])

            def invoke(context, *, _node=node, _impl=implementation,
                       _inputs=input_specs, _outputs=output_specs, _edges=edges):
                bound = dict(_node.input_values)
                for edge in _edges:
                    source_output = context["upstream"][edge.source_node]
                    if not isinstance(source_output, dict) or edge.source_port not in source_output:
                        raise ValueError(
                            f"Upstream output missing: {edge.source_node}.{edge.source_port}"
                        )
                    bound[edge.target_port] = source_output[edge.source_port]

                if set(bound) != set(_inputs):
                    missing = set(_inputs) - set(bound)
                    unknown = set(bound) - set(_inputs)
                    raise ValueError(f"Resolved input mismatch; missing={sorted(missing)}, "
                                     f"unknown={sorted(unknown)}")
                for name, value in bound.items():
                    _validate_value(value, _inputs[name].data_type, f"input {name}")

                result = _impl.handler(bound, dict(_node.config))
                if not isinstance(result, dict):
                    raise TypeError(f"{_node.node_id}: node handler must return an output mapping")
                if set(result) != set(_outputs):
                    raise ValueError(
                        f"{_node.node_id}: output keys must be exactly {sorted(_outputs)}; "
                        f"received {sorted(result)}"
                    )
                for name, value in result.items():
                    _validate_value(value, _outputs[name].data_type,
                                    f"output {_node.node_id}.{name}")
                return result

            self.engine.add_task(TaskDef(
                task_id=node_id,
                operation=definition.type_id,
                version=definition.version,
                environment=(
                    f"{implementation.environment}|implementation:{implementation.implementation_ref}"
                    f"|cache_scope:{implementation.cache_scope}"
                ),
                static_inputs={
                    "node_config": node.config,
                    "literal_inputs": node.input_values,
                },
                handler=invoke,
            ))

        for edge in self.graph.edges:
            self.engine.depends_on(edge.source_node, edge.target_node)

    def run(self, run_id: str, revision_id: str | None = None) -> dict[str, Any]:
        states = self.engine.run(run_id, revision_id=revision_id)
        outputs = {
            node_id: self.engine.tasks[node_id].output
            for node_id in self.graph.nodes
            if self.engine.tasks[node_id].state == "SUCCEEDED"
        }
        return {
            "run_id": run_id,
            "revision_id": revision_id,
            "graph_fingerprint": self.graph.fingerprint,
            "task_states": states,
            "outputs": outputs,
        }
