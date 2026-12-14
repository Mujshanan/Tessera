"""Canonical editor-independent graph contract for Tessera.

This is the single graph model used by authoring adapters and the Tessera runtime.
Editor-specific envelopes are translated at the boundary; they do not execute.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from types import MappingProxyType
from collections.abc import Mapping
import json
import math
from typing import Any

GRAPH_SCHEMA = "TESSERA-WORKFLOW-GRAPH-0.2"
_PRIMITIVES = {"number", "string", "boolean", "object", "array", "integer"}
_CARDINALITIES = {"one", "optional-one", "many"}


def _freeze_json(value: Any, path: str = "$") -> Any:
    """Validate JSON-compatible data and recursively freeze the snapshot."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path}: non-finite numbers are not permitted")
        return value
    if isinstance(value, Mapping):
        frozen = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path}: JSON object keys must be strings")
            frozen[key] = _freeze_json(item, f"{path}.{key}")
        return MappingProxyType(frozen)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json(item, f"{path}[{index}]") for index, item in enumerate(value))
    raise TypeError(f"{path}: unsupported JSON value {type(value).__name__}")


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _schema_type_matches(value: Any, expected: str) -> bool:
    checks = {
        "object": lambda v: isinstance(v, Mapping),
        "array": lambda v: isinstance(v, (list, tuple)),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
    }
    return checks.get(expected, lambda _: False)(value)


def _validate_config(config: Mapping[str, Any], schema: Mapping[str, Any], node_id: str) -> None:
    """Validate the documented JSON-schema subset used by node manifests."""
    expected_type = schema.get("type")
    if expected_type and not _schema_type_matches(config, expected_type):
        raise ValueError(f"{node_id}.config must be {expected_type}")
    for name in schema.get("required", ()):
        if name not in config:
            raise ValueError(f"{node_id}.config missing required setting: {name}")
    properties = schema.get("properties", {})
    if not isinstance(properties, Mapping):
        raise ValueError(f"{node_id}.config schema properties must be an object")
    for name, value in config.items():
        if name not in properties:
            if schema.get("additionalProperties") is False:
                raise ValueError(f"{node_id}.config contains unknown setting: {name}")
            continue
        spec = properties[name]
        if not isinstance(spec, Mapping):
            raise ValueError(f"{node_id}.config schema for {name} must be an object")
        prop_type = spec.get("type")
        if prop_type and not _schema_type_matches(value, prop_type):
            raise ValueError(f"{node_id}.config.{name} must be {prop_type}")
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError(f"{node_id}.config.{name} is not an allowed value")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _check_value(value: Any, data_type: str, port_name: str) -> None:
    checks = {
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "string": lambda v: isinstance(v, str),
        "boolean": lambda v: isinstance(v, bool),
        "object": lambda v: isinstance(v, Mapping),
        "array": lambda v: isinstance(v, (list, tuple)),
    }
    if data_type not in checks or not checks[data_type](value):
        raise ValueError(f"{port_name}: {data_type} value required")


@dataclass(frozen=True, slots=True)
class PortSpec:
    name: str
    data_type: str
    unit: str | None = None
    required: bool = True
    schema_version: str = "1"
    cardinality: str = "one"
    domain: str | None = None
    provenance_guarantees: tuple[str, ...] = ()
    provenance_requirements: tuple[str, ...] = ()
    domain_guarantees: tuple[str, ...] = ()
    domain_requirements: tuple[str, ...] = ()
    schema_id: str | None = None
    dimension: str | None = None
    coordinate_system: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Port name must be non-empty")
        if self.data_type not in _PRIMITIVES:
            raise ValueError(f"Unsupported port data type: {self.data_type}")
        if self.cardinality not in _CARDINALITIES:
            raise ValueError(f"Unsupported port cardinality: {self.cardinality}")
        for name in ("unit", "schema_id", "dimension", "coordinate_system"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"Port {name} must be a non-empty string when declared")
        if self.unit is not None and self.dimension is None:
            # Legacy ports remain valid during the migration, but new
            # Node Contract manifests require dimensions for physical units.
            pass
        if not isinstance(self.required, bool):
            raise TypeError("Port required must be boolean")
        for name in ("provenance_guarantees", "provenance_requirements",
                     "domain_guarantees", "domain_requirements"):
            values = tuple(getattr(self, name))
            if any(not isinstance(item, str) or not item.strip() for item in values):
                raise ValueError(f"{name} must contain non-empty strings")
            object.__setattr__(self, name, values)


def _check_port_value(value: Any, port: "PortSpec", label: str) -> None:
    if port.cardinality == "many":
        if not isinstance(value, (list, tuple)):
            raise ValueError(f"{label}: array of {port.data_type} values required")
        for index, item in enumerate(value):
            _check_value(item, port.data_type, f"{label}[{index}]")
    else:
        _check_value(value, port.data_type, label)


def _port_dict(port: "PortSpec") -> dict[str, Any]:
    return {
        "name": port.name, "data_type": port.data_type, "unit": port.unit,
        "required": port.required, "schema_version": port.schema_version,
        "cardinality": port.cardinality, "domain": port.domain,
        "schema_id": port.schema_id, "dimension": port.dimension,
        "coordinate_system": port.coordinate_system,
        "provenance_guarantees": list(port.provenance_guarantees),
        "provenance_requirements": list(port.provenance_requirements),
        "domain_guarantees": list(port.domain_guarantees),
        "domain_requirements": list(port.domain_requirements),
    }


@dataclass(frozen=True, slots=True)
class NodeType:
    """Versioned manifest for one executable operation."""
    type_id: str
    version: str
    implementation_ref: str
    inputs: tuple[PortSpec, ...] = ()
    outputs: tuple[PortSpec, ...] = ()
    config_schema: Mapping[str, Any] = field(default_factory=dict)
    execution_class: str = "pure"
    determinism_policy: str = "deterministic"
    required_capabilities: tuple[str, ...] = ()
    cal_policy: str = "required"
    lifecycle_status: str = "active"
    display_name: str | None = None
    description: str = ""
    category: str | None = None

    def __post_init__(self) -> None:
        for name in ("type_id", "version", "implementation_ref"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} is required")
        object.__setattr__(self, "inputs", tuple(self.inputs))
        object.__setattr__(self, "outputs", tuple(self.outputs))
        capabilities = tuple(self.required_capabilities)
        if any(not isinstance(item, str) or not item.strip() for item in capabilities):
            raise ValueError("required_capabilities must contain non-empty strings")
        if len(capabilities) != len(set(capabilities)):
            raise ValueError("required_capabilities must not contain duplicates")
        object.__setattr__(self, "required_capabilities", capabilities)
        if self.execution_class not in {"pure", "io", "solver", "external"}:
            raise ValueError(f"Unsupported execution class: {self.execution_class}")
        if self.determinism_policy not in {"deterministic", "seeded", "nondeterministic"}:
            raise ValueError(f"Unsupported determinism policy: {self.determinism_policy}")
        if self.cal_policy not in {"required", "optional", "exempt"}:
            raise ValueError(f"Unsupported CAL policy: {self.cal_policy}")
        if self.determinism_policy == "seeded" and not any(
            port.name == "seed" and port.data_type == "integer" and port.required
            for port in self.inputs
        ):
            raise ValueError(
                "Seeded determinism requires a required integer input port named 'seed'"
            )
        object.__setattr__(self, "config_schema", _freeze_json(self.config_schema, "config_schema"))
        for label, ports in (("input", self.inputs), ("output", self.outputs)):
            names = [port.name for port in ports]
            if len(names) != len(set(names)):
                raise ValueError(f"Duplicate {label} port name on {self.type_id}")
        if self.lifecycle_status not in {"active", "deprecated", "disabled"}:
            raise ValueError(f"Unsupported lifecycle status: {self.lifecycle_status}")


@dataclass(frozen=True, slots=True)
class NodeInstance:
    node_id: str
    type_id: str
    type_version: str
    config: Mapping[str, Any] = field(default_factory=dict)
    input_values: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.node_id, self.type_id, self.type_version)):
            raise ValueError("Node instance identity and type version are required")
        object.__setattr__(self, "config", _freeze_json(self.config, f"{self.node_id}.config"))
        object.__setattr__(self, "input_values", _freeze_json(self.input_values, f"{self.node_id}.input_values"))


@dataclass(frozen=True, slots=True)
class GraphEdge:
    source_node: str
    source_port: str
    target_node: str
    target_port: str

    def __post_init__(self) -> None:
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.source_node, self.source_port, self.target_node, self.target_port)):
            raise ValueError("Edge endpoints and port names must be non-empty")


@dataclass(frozen=True, slots=True)
class ExternalInputContract:
    node_id: str
    port: str
    source_ref: str
    domain: str | None = None
    provenance_guarantees: tuple[str, ...] = ()
    domain_guarantees: tuple[str, ...] = ()
    unit: str | None = None
    dimension: str | None = None
    coordinate_system: str | None = None
    schema_id: str | None = None


class WorkflowGraph:
    """Mutable graph builder; compiled runtimes consume an isolated snapshot."""

    def __init__(self, graph_id: str, schema_version: str = GRAPH_SCHEMA, *,
                 project_id: str = "", graph_revision: str = "",
                 source: Mapping[str, Any] | None = None,
                 metadata: Mapping[str, Any] | None = None):
        if not isinstance(graph_id, str) or not graph_id.strip():
            raise ValueError("graph_id is required")
        if schema_version != GRAPH_SCHEMA:
            raise ValueError(f"Unsupported graph schema: {schema_version}")
        self.graph_id = graph_id
        self.schema_version = schema_version
        self.project_id = project_id
        self.graph_revision = graph_revision
        self.source = _freeze_json(source or {}, "source")
        self.metadata = _freeze_json(metadata or {}, "metadata")
        self.node_types: dict[tuple[str, str], NodeType] = {}
        self.nodes: dict[str, NodeInstance] = {}
        self.edges: list[GraphEdge] = []
        self.external_input_contracts: dict[tuple[str, str], ExternalInputContract] = {}
        self.declared_inputs: set[tuple[str, str]] = set()
        self.declared_outputs: set[tuple[str, str]] = set()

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

    def declare_external_input(self, contract: ExternalInputContract) -> None:
        key = (contract.node_id, contract.port)
        if key in self.external_input_contracts:
            raise ValueError(f"Duplicate external input contract: {key}")
        self.external_input_contracts[key] = contract

    def declare_input(self, node_id: str, port: str) -> None:
        self.declared_inputs.add((node_id, port))

    def declare_output(self, node_id: str, port: str) -> None:
        self.declared_outputs.add((node_id, port))

    def _ports(self, node_id: str) -> NodeType:
        node = self.nodes[node_id]
        return self.node_types[(node.type_id, node.type_version)]

    def validate(self) -> list[str]:
        if not self.nodes:
            raise ValueError("Workflow graph must contain at least one node")
        incoming: dict[tuple[str, str], int] = {}
        adjacency = {node_id: set() for node_id in self.nodes}
        edge_sources: dict[tuple[str, str], PortSpec] = {}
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
                raise ValueError(f"Port type mismatch: {edge.source_node}.{source.name} -> {edge.target_node}.{target.name}")
            if source.dimension != target.dimension and (
                source.dimension is not None or target.dimension is not None
            ):
                raise ValueError(
                    f"Port physical dimension mismatch: {edge.source_node}.{source.name} "
                    f"({source.dimension}) -> {edge.target_node}.{target.name} "
                    f"({target.dimension})"
                )
            if source.unit != target.unit:
                raise ValueError(
                    f"Port unit mismatch: {edge.source_node}.{source.name} "
                    f"({source.unit}) -> {edge.target_node}.{target.name} "
                    f"({target.unit}); insert an explicit conversion node"
                )
            if source.coordinate_system != target.coordinate_system and (
                source.coordinate_system is not None or target.coordinate_system is not None
            ):
                raise ValueError(
                    f"Port coordinate system mismatch: {edge.source_node}.{source.name} "
                    f"({source.coordinate_system}) -> {edge.target_node}.{target.name} "
                    f"({target.coordinate_system}); insert an explicit transformation node"
                )
            if source.schema_id != target.schema_id and (
                source.schema_id is not None or target.schema_id is not None
            ):
                raise ValueError(
                    f"Port schema identifier mismatch: {edge.source_node}.{source.name} "
                    f"({source.schema_id}) -> {edge.target_node}.{target.name} "
                    f"({target.schema_id})"
                )
            if source.schema_version != target.schema_version:
                raise ValueError(f"Port schema mismatch: {edge.source_node}.{source.name} -> {edge.target_node}.{target.name}")
            if source.domain and target.domain and source.domain != target.domain:
                raise ValueError(f"Port domain mismatch: {edge.source_node}.{source.name} -> {edge.target_node}.{target.name}")
            if not set(target.provenance_requirements).issubset(source.provenance_guarantees):
                raise ValueError(f"Port provenance requirements are not met: {edge.target_node}.{target.name}")
            if not set(target.domain_requirements).issubset(source.domain_guarantees):
                raise ValueError(f"Port domain requirements are not met: {edge.target_node}.{target.name}")
            key = (edge.target_node, edge.target_port)
            incoming[key] = incoming.get(key, 0) + 1
            if incoming[key] > 1 and target.cardinality != "many":
                raise ValueError(f"Input port has multiple producers: {edge.target_node}.{edge.target_port}")
            edge_sources[key] = source
            adjacency[edge.source_node].add(edge.target_node)

        for node_id, port_name in self.declared_inputs:
            if node_id not in self.nodes or port_name not in {p.name for p in self._ports(node_id).inputs}:
                raise ValueError(f"Declared graph input references unknown input: {node_id}.{port_name}")
        for node_id, port_name in self.declared_outputs:
            if node_id not in self.nodes or port_name not in {p.name for p in self._ports(node_id).outputs}:
                raise ValueError(f"Declared graph output references unknown output: {node_id}.{port_name}")

        for key, contract in self.external_input_contracts.items():
            node_id, port_name = key
            if node_id not in self.nodes:
                raise ValueError(f"External input references unknown node: {node_id}")
            input_ports = {p.name: p for p in self._ports(node_id).inputs}
            if port_name not in input_ports:
                raise ValueError(f"External input references unknown port: {node_id}.{port_name}")
            if key in incoming:
                raise ValueError(f"External input cannot also have a graph producer: {node_id}.{port_name}")
            if not isinstance(contract.source_ref, str) or not contract.source_ref.strip():
                raise ValueError(f"External input source_ref is required: {node_id}.{port_name}")
            port = input_ports[port_name]
            if port.domain and contract.domain and port.domain != contract.domain:
                raise ValueError(
                    f"External input domain mismatch: {node_id}.{port_name}; "
                    f"expected={port.domain!r}, received={contract.domain!r}"
                )
            physical_metadata_required = any((
                port.dimension is not None,
                port.coordinate_system is not None,
                port.schema_id is not None,
            ))
            if physical_metadata_required:
                for field_name in ("unit", "dimension", "coordinate_system", "schema_id"):
                    expected = getattr(port, field_name)
                    received = getattr(contract, field_name)
                    if expected != received:
                        raise ValueError(
                            f"External input {field_name} mismatch: {node_id}.{port_name}; "
                            f"expected={expected!r}, received={received!r}"
                        )
            if not set(port.provenance_requirements).issubset(contract.provenance_guarantees):
                raise ValueError(
                    f"External input provenance requirements are not met: {node_id}.{port_name}"
                )
            if not set(port.domain_requirements).issubset(contract.domain_guarantees):
                raise ValueError(
                    f"External input domain requirements are not met: {node_id}.{port_name}"
                )

        for node_id, node in self.nodes.items():
            definition = self._ports(node_id)
            _validate_config(node.config, definition.config_schema, node_id)
            input_ports = {p.name: p for p in definition.inputs}
            unknown_values = set(node.input_values) - set(input_ports)
            if unknown_values:
                raise ValueError(f"Unknown literal input(s) on {node_id}: {sorted(unknown_values)}")
            for name, value in node.input_values.items():
                key = (node_id, name)
                if key in incoming or key in self.external_input_contracts:
                    raise ValueError(f"Input {node_id}.{name} has conflicting bindings")
                _check_port_value(value, input_ports[name], f"{node_id}.{name}")
            for name, port in input_ports.items():
                key = (node_id, name)
                bound = key in incoming or key in self.external_input_contracts or name in node.input_values
                if port.required and not bound:
                    raise ValueError(f"Required input is unbound: {node_id}.{name}")
                if not port.required and not bound:
                    continue

        indegree = {node_id: 0 for node_id in self.nodes}
        for targets in adjacency.values():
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

    def snapshot(self) -> "WorkflowGraph":
        """Return an isolated snapshot containing only types used by this graph."""
        clone = WorkflowGraph(
            self.graph_id, self.schema_version, project_id=self.project_id,
            graph_revision=self.graph_revision, source=_thaw_json(self.source),
            metadata=_thaw_json(self.metadata),
        )
        used = {(node.type_id, node.type_version) for node in self.nodes.values()}
        for key in sorted(used):
            if key not in self.node_types:
                raise ValueError(f"Unregistered node type/version: {key}")
            clone.register_type(self.node_types[key])
        for node in sorted(self.nodes.values(), key=lambda item: item.node_id):
            clone.add_node(node)
        for edge in sorted(self.edges, key=lambda item: (
            item.source_node, item.source_port, item.target_node, item.target_port
        )):
            clone.connect(edge)
        for key in sorted(self.external_input_contracts):
            clone.declare_external_input(self.external_input_contracts[key])
        clone.declared_inputs = set(self.declared_inputs)
        clone.declared_outputs = set(self.declared_outputs)
        clone.validate()
        return clone

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        used = {(node.type_id, node.type_version) for node in self.nodes.values()}
        return {
            "schema": self.schema_version,
            "graph_id": self.graph_id,
            "project_id": self.project_id,
            "graph_revision": self.graph_revision,
            "source": _thaw_json(self.source),
            "metadata": _thaw_json(self.metadata),
            "node_types": [
                {
                    "type_id": item.type_id, "version": item.version,
                    "implementation_ref": item.implementation_ref,
                    "inputs": [_port_dict(port) for port in item.inputs],
                    "outputs": [_port_dict(port) for port in item.outputs],
                    "config_schema": _thaw_json(item.config_schema),
                    "execution_class": item.execution_class,
                    "determinism_policy": item.determinism_policy,
                    "required_capabilities": list(item.required_capabilities),
                    "cal_policy": item.cal_policy,
                    "lifecycle_status": item.lifecycle_status,
                    "display_name": item.display_name,
                    "description": item.description,
                    "category": item.category,
                }
                for key, item in sorted(self.node_types.items()) if key in used
            ],
            "nodes": [
                {
                    "node_id": node.node_id, "type_id": node.type_id,
                    "type_version": node.type_version,
                    "config": _thaw_json(node.config),
                    "input_values": _thaw_json(node.input_values),
                }
                for _, node in sorted(self.nodes.items())
            ],
            "edges": [
                {
                    "source_node": edge.source_node, "source_port": edge.source_port,
                    "target_node": edge.target_node, "target_port": edge.target_port,
                }
                for edge in sorted(self.edges, key=lambda e: (
                    e.source_node, e.source_port, e.target_node, e.target_port
                ))
            ],
            "declared_inputs": [
                {"node_id": node_id, "port": port}
                for node_id, port in sorted(self.declared_inputs)
            ],
            "declared_outputs": [
                {"node_id": node_id, "port": port}
                for node_id, port in sorted(self.declared_outputs)
            ],
            "external_input_contracts": [
                {
                    "node_id": item.node_id, "port": item.port,
                    "source_ref": item.source_ref, "domain": item.domain,
                    "provenance_guarantees": list(item.provenance_guarantees),
                    "domain_guarantees": list(item.domain_guarantees),
                    "unit": item.unit, "dimension": item.dimension,
                    "coordinate_system": item.coordinate_system,
                    "schema_id": item.schema_id,
                }
                for _, item in sorted(self.external_input_contracts.items())
            ],
        }

    @property
    def fingerprint(self) -> str:
        # Editor layout and viewport metadata are serialized for round-tripping,
        # but are not part of engineering graph identity.
        payload = self.to_dict()
        payload.pop("metadata", None)
        return sha256(_canonical_json(payload).encode("utf-8")).hexdigest()
