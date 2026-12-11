"""Import adapter for editor-neutral GraphEnvelope payloads.

The envelope/manifests are normalized into the canonical tessera_core graph
model. This module does not execute graphs or retain a second runtime.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from typing import Any

from tessera_core.graph_contract import (
    ExternalInputContract, GraphEdge, NodeInstance, NodeType, PortSpec, WorkflowGraph,
)


def _required_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TypeError(f"{label} must be a non-empty string")
    return value


def _sequence(value: Any, label: str) -> tuple:
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"{label} must be a list or tuple")
    return tuple(value)


def _port(value: Mapping[str, Any]) -> PortSpec:
    value = _as_mapping(value, "port")
    return PortSpec(
        name=_required_string(value.get("name"), "port.name"),
        data_type=_required_string(value.get("data_type"), "port.data_type"),
        unit=value.get("unit"),
        required=value.get("required", True),
        schema_version=_required_string(value.get("schema_version", "1"), "port.schema_version"),
        cardinality=_required_string(value.get("cardinality", "one"), "port.cardinality"),
        domain=value.get("domain"),
        provenance_guarantees=tuple(value.get("provenance_guarantees", ())),
        provenance_requirements=tuple(value.get("provenance_requirements", ())),
        domain_guarantees=tuple(value.get("domain_guarantees", ())),
        domain_requirements=tuple(value.get("domain_requirements", ())),
    )


def _as_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    if is_dataclass(value):
        result = asdict(value)
        if isinstance(result, Mapping):
            return result
    raise TypeError(f"{label} must be a mapping or dataclass")


def _node_type(value: Any) -> NodeType:
    if isinstance(value, NodeType):
        return value
    value = _as_mapping(value, "manifest")
    return NodeType(
        type_id=_required_string(value.get("type_id"), "manifest.type_id"),
        version=_required_string(value.get("version"), "manifest.version"),
        implementation_ref=_required_string(value.get("implementation_ref"), "manifest.implementation_ref"),
        inputs=tuple(_port(item) for item in value.get("inputs", ())),
        outputs=tuple(_port(item) for item in value.get("outputs", ())),
        config_schema=value.get("config_schema", {}),
        execution_class=_required_string(value.get("execution_class", "pure"), "manifest.execution_class"),
        determinism_policy=_required_string(value.get("determinism_policy", "deterministic"), "manifest.determinism_policy"),
        required_capabilities=tuple(value.get("required_capabilities", ())),
        cal_policy=_required_string(value.get("cal_policy", "required"), "manifest.cal_policy"),
        lifecycle_status=str(value.get("lifecycle_status", "active")),
        display_name=value.get("display_name"),
        description=value.get("description", ""),
        category=value.get("category"),
    )


def graph_from_envelope(
    envelope: Mapping[str, Any] | Any,
    manifests: Mapping[tuple[str, str], NodeType | Mapping[str, Any]] | Any,
) -> WorkflowGraph:
    """Normalize the editor envelope used by the early Dify contract branch.

    Exact manifest versions are required. Unused manifests are intentionally
    omitted from the graph fingerprint.
    """
    envelope = _as_mapping(envelope, "graph envelope")
    for name in ("contract_version", "graph_id", "graph_revision", "project_id", "nodes", "edges"):
        if name not in envelope:
            raise ValueError(f"graph envelope missing required field: {name}")
    if _required_string(envelope["contract_version"], "contract_version") != "0.1":
        raise ValueError(f"unsupported editor envelope version: {envelope['contract_version']}")
    graph_id = _required_string(envelope["graph_id"], "graph_id")
    project_id = _required_string(envelope["project_id"], "project_id")
    graph_revision = _required_string(envelope["graph_revision"], "graph_revision")
    nodes = tuple(_as_mapping(item, "node") for item in _sequence(envelope["nodes"], "nodes"))
    edges = tuple(_as_mapping(item, "edge") for item in _sequence(envelope["edges"], "edges"))

    graph = WorkflowGraph(
        graph_id,
        project_id=project_id,
        graph_revision=graph_revision,
        source=envelope.get("source", {}),
        metadata=envelope.get("metadata", {}),
    )
    used = {(_required_string(node.get("type_id"), "node.type_id"), _required_string(node.get("version"), "node.version")) for node in nodes}
    normalized = {}
    for key in sorted(used):
        if isinstance(manifests, Mapping):
            manifest = manifests.get(key)
        else:
            resolver = getattr(manifests, "resolve", None)
            manifest = resolver(*key) if callable(resolver) else None
        if manifest is None:
            raise ValueError(f"unresolved exact node manifest: {key[0]}@{key[1]}")
        normalized[key] = _node_type(manifest)
        if (normalized[key].type_id, normalized[key].version) != key:
            raise ValueError(f"manifest identity mismatch for {key}")
        graph.register_type(normalized[key])

    for item in nodes:
        graph.add_node(NodeInstance(
            node_id=_required_string(item.get("node_id"), "node.node_id"),
            type_id=_required_string(item.get("type_id"), "node.type_id"),
            type_version=_required_string(item.get("version"), "node.version"),
            config=item.get("config", {}),
            input_values=item.get("input_values", {}),
        ))
    for item in edges:
        source, target = item["source"], item["target"]
        graph.connect(GraphEdge(
            _required_string(source.get("node_id"), "edge.source.node_id"), _required_string(source.get("port"), "edge.source.port"),
            _required_string(target.get("node_id"), "edge.target.node_id"), _required_string(target.get("port"), "edge.target.port"),
        ))
    for item in envelope.get("declared_inputs", ()):
        graph.declare_input(_required_string(item.get("node_id"), "declared_input.node_id"), _required_string(item.get("port"), "declared_input.port"))
    for item in envelope.get("declared_outputs", ()):
        graph.declare_output(_required_string(item.get("node_id"), "declared_output.node_id"), _required_string(item.get("port"), "declared_output.port"))
    for item in envelope.get("external_input_contracts", ()):
        graph.declare_external_input(ExternalInputContract(
            node_id=_required_string(item.get("node_id"), "external_input.node_id"),
            port=_required_string(item.get("port"), "external_input.port"),
            source_ref=_required_string(item.get("source_ref"), "external_input.source_ref"),
            domain=item.get("domain"),
            provenance_guarantees=tuple(item.get("provenance_guarantees", ())),
            domain_guarantees=tuple(item.get("domain_guarantees", ())),
        ))
    graph.validate()
    return graph
