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


def _port(value: Mapping[str, Any]) -> PortSpec:
    return PortSpec(
        name=str(value["name"]),
        data_type=str(value["data_type"]),
        unit=value.get("unit"),
        required=value.get("required", True),
        schema_version=str(value.get("schema_version", "1")),
        cardinality=str(value.get("cardinality", "one")),
        domain=value.get("domain"),
        provenance_guarantees=tuple(value.get("provenance_guarantees", ())),
        provenance_requirements=tuple(value.get("provenance_requirements", ())),
        domain_guarantees=tuple(value.get("domain_guarantees", ())),
        domain_requirements=tuple(value.get("domain_requirements", ())),
        schema_id=value.get("schema_id"),
        dimension=value.get("dimension"),
        coordinate_system=value.get("coordinate_system"),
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
        type_id=str(value["type_id"]),
        version=str(value["version"]),
        implementation_ref=str(value.get("implementation_ref", "unbound")),
        inputs=tuple(_port(item) for item in value.get("inputs", ())),
        outputs=tuple(_port(item) for item in value.get("outputs", ())),
        config_schema=value.get("config_schema", {}),
        execution_class=str(value.get("execution_class", "pure")),
        determinism_policy=str(value.get("determinism_policy", "deterministic")),
        required_capabilities=tuple(value.get("required_capabilities", ())),
        cal_policy=str(value.get("cal_policy", "required")),
        lifecycle_status=str(value.get("lifecycle_status", "active")),
        display_name=value.get("display_name"),
        description=str(value.get("description", "")),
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
    if str(envelope["contract_version"]) != "0.1":
        raise ValueError(f"unsupported editor envelope version: {envelope['contract_version']}")

    graph = WorkflowGraph(
        str(envelope["graph_id"]),
        project_id=str(envelope["project_id"]),
        graph_revision=str(envelope["graph_revision"]),
        source=envelope.get("source", {}),
        metadata=envelope.get("metadata", {}),
    )
    used = {(str(node["type_id"]), str(node["version"])) for node in envelope["nodes"]}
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

    for item in envelope["nodes"]:
        graph.add_node(NodeInstance(
            node_id=str(item["node_id"]),
            type_id=str(item["type_id"]),
            type_version=str(item["version"]),
            config=item.get("config", {}),
            input_values=item.get("input_values", {}),
        ))
    for item in envelope["edges"]:
        source, target = item["source"], item["target"]
        graph.connect(GraphEdge(
            str(source["node_id"]), str(source["port"]),
            str(target["node_id"]), str(target["port"]),
        ))
    for item in envelope.get("declared_inputs", ()):
        graph.declare_input(str(item["node_id"]), str(item["port"]))
    for item in envelope.get("declared_outputs", ()):
        graph.declare_output(str(item["node_id"]), str(item["port"]))
    for item in envelope.get("external_input_contracts", ()):
        graph.declare_external_input(ExternalInputContract(
            node_id=str(item["node_id"]),
            port=str(item["port"]),
            source_ref=str(item["source_ref"]),
            domain=item.get("domain"),
            provenance_guarantees=tuple(item.get("provenance_guarantees", ())),
            domain_guarantees=tuple(item.get("domain_guarantees", ())),
            unit=item.get("unit"),
            dimension=item.get("dimension"),
            coordinate_system=item.get("coordinate_system"),
            schema_id=item.get("schema_id"),
        ))
    graph.validate()
    return graph
