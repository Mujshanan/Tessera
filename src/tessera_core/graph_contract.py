"""Canonical, serializable workflow-graph contracts for Tessera.

This module defines the graph specification only. It does not execute node code,
load plugins, access files, or make engineering acceptance decisions. Runtime
execution remains in WorkflowEngine; CAL remains the independent assurance layer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
from typing import Any

GRAPH_SCHEMA = "TESSERA-WORKFLOW-GRAPH-0.1"
_PRIMITIVES = {"number", "string", "boolean", "object", "array"}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _check_value(value: Any, data_type: str, port_name: str) -> None:
    if data_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{port_name}: finite number required")
    elif data_type == "string":
        if not isinstance(value, str):
            raise ValueError(f"{port_name}: string required")
    elif data_type == "boolean":
        if not isinstance(value, bool):
            raise ValueError(f"{port_name}: boolean required")
    elif data_type == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{port_name}: object required")
    elif data_type == "array":
        if not isinstance(value, list):
            raise ValueError(f"{port_name}: array required")


@dataclass(frozen=True)
class PortSpec:
    """A typed node port. Units are explicit metadata, never inferred."""

    name: str
    data_type: str
    unit: str | None = None
    required: bool = True

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Port name must be non-empty")
        if self.data_type not in _PRIMITIVES:
            raise ValueError(f"Unsupported port data type: {self.data_type}")
        if self.unit is not None and (not isinstance(self.unit, str) or not self.unit.strip()):
            raise ValueError("Port unit must be a non-empty string or None")


@dataclass(frozen=True)
class NodeType:
    """Versioned operation contract; implementation_ref is an opaque registry key."""

    type_id: str
    version: str
    implementation_ref: str
    inputs: tuple[PortSpec, ...] = ()
    outputs: tuple[PortSpec, ...] = ()

    def __post_init__(self) -> None:
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.type_id, self.version, self.implementation_ref)):
            raise ValueError("Node type identity, version and implementation_ref are required")
        for group_name, ports in (("input", self.inputs), ("output", self.outputs)):
            names = [port.name for port in ports]
            if len(names) != len(set(names)):
                raise ValueError(f"Duplicate {group_name} port name on {self.type_id}")


@dataclass(frozen=True)
class NodeInstance:
    """A node occurrence in a graph, bound to an exact node type/version."""

    node_id: str
    type_id: str
    type_version: str
    config: dict[str, Any] = field(default_factory=dict)
    input_values: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.node_id, self.type_id, self.type_version)):
            raise ValueError("Node instance identity and type version are required")
        if not isinstance(self.config, dict) or not isinstance(self.input_values, dict):
            raise TypeError("Node config and input_values must be objects")


@dataclass(frozen=True)
class GraphEdge:
    source_node: str
    source_port: str
    target_node: str
    target_port: str

    def __post_init__(self) -> None:
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.source_node, self.source_port, self.target_node, self.target_port)):
            raise ValueError("Edge endpoints and port names must be non-empty")


class WorkflowGraph:
    """Immutable-by-convention graph specification with deterministic validation."""

    def __init__(self, graph_id: str, schema_version: str = GRAPH_SCHEMA):
        if not graph_id or not graph_id.strip():
            raise ValueError("graph_id is required")
        if schema_version != GRAPH_SCHEMA:
            raise ValueError(f"Unsupported graph schema: {schema_version}")
        self.graph_id = graph_id
        self.schema_version = schema_version
        self.node_types: dict[tuple[str, str], NodeType] = {}
        self.nodes: dict[str, NodeInstance] = {}
        self.edges: list[GraphEdge] = []

    def register_type(self, node_type: NodeType) -> None:
        key = (node_type.type_id, node_type.version)
        if key in self.node_types:
            raise ValueError(f"Duplicate node type registration: {key}")
        self.node_types[key] = node_type

    def add_node(self, node: NodeInstance) -> None:
        if node.node_id in self.nodes:
            raise ValueError(f"Duplicate node ID: {node.node_id}")
        if (node.type_id, node.type_version) not in self.node_types:
            raise ValueError(f"Unregistered node type/version: {node.type_id}@{node.type_version}")
        self.nodes[node.node_id] = node

    def connect(self, edge: GraphEdge) -> None:
        if edge in self.edges:
            raise ValueError("Duplicate graph edge")
        self.edges.append(edge)

    def _ports(self, node_id: str) -> NodeType:
        node = self.nodes[node_id]
        return self.node_types[(node.type_id, node.type_version)]

    def validate(self) -> list[str]:
        if not self.nodes:
            raise ValueError("Workflow graph must contain at least one node")
        incoming: dict[tuple[str, str], int] = {}
        adjacency = {node_id: set() for node_id in self.nodes}
        for edge in self.edges:
            if edge.source_node not in self.nodes or edge.target_node not in self.nodes:
                raise ValueError("Graph edge references an unknown node")
            source_type = self._ports(edge.source_node)
            target_type = self._ports(edge.target_node)
            source_ports = {p.name: p for p in source_type.outputs}
            target_ports = {p.name: p for p in target_type.inputs}
            if edge.source_port not in source_ports:
                raise ValueError(f"Unknown output port: {edge.source_node}.{edge.source_port}")
            if edge.target_port not in target_ports:
                raise ValueError(f"Unknown input port: {edge.target_node}.{edge.target_port}")
            source, target = source_ports[edge.source_port], target_ports[edge.target_port]
            if source.data_type != target.data_type:
                raise ValueError(
                    f"Port type mismatch: {edge.source_node}.{source.name} "
                    f"({source.data_type}) -> {edge.target_node}.{target.name} ({target.data_type})"
                )
            if source.unit != target.unit:
                raise ValueError(
                    f"Port unit mismatch: {edge.source_node}.{source.name} "
                    f"({source.unit}) -> {edge.target_node}.{target.name} ({target.unit}); "
                    "insert an explicit conversion node"
                )
            key = (edge.target_node, edge.target_port)
            incoming[key] = incoming.get(key, 0) + 1
            if incoming[key] > 1:
                raise ValueError(f"Input port has multiple producers: {edge.target_node}.{edge.target_port}")
            adjacency[edge.source_node].add(edge.target_node)

        for node_id, node in self.nodes.items():
            definition = self._ports(node_id)
            input_ports = {p.name: p for p in definition.inputs}
            unknown_values = set(node.input_values) - set(input_ports)
            if unknown_values:
                raise ValueError(f"Unknown literal input(s) on {node_id}: {sorted(unknown_values)}")
            for name, value in node.input_values.items():
                if (node_id, name) in incoming:
                    raise ValueError(f"Input {node_id}.{name} cannot be both connected and literal-bound")
                _check_value(value, input_ports[name].data_type, f"{node_id}.{name}")
            for name, port in input_ports.items():
                if port.required and (node_id, name) not in incoming and name not in node.input_values:
                    raise ValueError(f"Required input is unbound: {node_id}.{name}")

        indegree = {node_id: 0 for node_id in self.nodes}
        for source, targets in adjacency.items():
            for target in targets:
                indegree[target] += 1
        ready = sorted(node_id for node_id, degree in indegree.items() if degree == 0)
        order: list[str] = []
        while ready:
            current = ready.pop(0)
            order.append(current)
            for target in sorted(adjacency[current]):
                indegree[target] -= 1
                if indegree[target] == 0:
                    ready.append(target)
                    ready.sort()
        if len(order) != len(self.nodes):
            raise ValueError("Workflow graph contains a dependency cycle")
        return order

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "schema": self.schema_version,
            "graph_id": self.graph_id,
            "node_types": [
                {
                    "type_id": item.type_id,
                    "version": item.version,
                    "implementation_ref": item.implementation_ref,
                    "inputs": [vars(port) for port in item.inputs],
                    "outputs": [vars(port) for port in item.outputs],
                }
                for _, item in sorted(self.node_types.items())
            ],
            "nodes": [
                {
                    "node_id": node.node_id,
                    "type_id": node.type_id,
                    "type_version": node.type_version,
                    "config": node.config,
                    "input_values": node.input_values,
                }
                for _, node in sorted(self.nodes.items())
            ],
            "edges": [
                {
                    "source_node": edge.source_node,
                    "source_port": edge.source_port,
                    "target_node": edge.target_node,
                    "target_port": edge.target_port,
                }
                for edge in sorted(self.edges, key=lambda e: (
                    e.source_node, e.source_port, e.target_node, e.target_port
                ))
            ],
        }

    @property
    def fingerprint(self) -> str:
        return sha256(_canonical_json(self.to_dict()).encode("utf-8")).hexdigest()
