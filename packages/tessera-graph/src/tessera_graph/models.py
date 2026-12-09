"""Typed, editor-independent data model for Tessera workflow graphs.

The model intentionally contains no Dify-specific types. Editor adapters must
translate their source representation into these canonical structures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class PortSpec:
    name: str
    data_type: str
    schema_version: str = "1"
    unit: str | None = None
    cardinality: str = "one"
    required: bool = True
    domain: str | None = None
    provenance_guarantees: tuple[str, ...] = ()
    provenance_requirements: tuple[str, ...] = ()
    domain_guarantees: tuple[str, ...] = ()
    domain_requirements: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExternalInputContract:
    """Declared metadata for one value supplied from outside the graph.

    These fields describe the claimed source and guarantees. They do not prove
    payload identity or validate the external artifact; runtime evidence must.
    """
    node_id: str
    port: str
    source_ref: str
    domain: str | None = None
    provenance_guarantees: tuple[str, ...] = ()
    domain_guarantees: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class NodeManifest:
    type_id: str
    version: str
    inputs: tuple[PortSpec, ...] = ()
    outputs: tuple[PortSpec, ...] = ()
    config_schema: Mapping[str, Any] = field(default_factory=dict)
    execution_class: str = "pure"
    determinism_policy: str = "deterministic"
    required_capabilities: tuple[str, ...] = ()
    cal_policy: str = "required"
    implementation_ref: str = "unbound"
    display_name: str | None = None
    description: str = ""
    category: str | None = None
    lifecycle_status: str = "active"
    replacement_type_id: str | None = None
    replacement_version: str | None = None
    sunset_at: str | None = None


@dataclass(frozen=True, slots=True)
class NodeInstance:
    node_id: str
    type_id: str
    version: str
    config: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PortRef:
    node_id: str
    port: str


@dataclass(frozen=True, slots=True)
class Edge:
    source: PortRef
    target: PortRef


@dataclass(frozen=True, slots=True)
class GraphEnvelope:
    contract_version: str
    graph_id: str
    graph_revision: str
    project_id: str
    nodes: tuple[NodeInstance, ...]
    edges: tuple[Edge, ...]
    declared_inputs: tuple[PortRef, ...] = ()
    declared_outputs: tuple[PortRef, ...] = ()
    source: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)
    external_input_contracts: tuple[ExternalInputContract, ...] = ()


def _port_ref(value: Mapping[str, Any]) -> PortRef:
    return PortRef(node_id=str(value["node_id"]), port=str(value["port"]))


def graph_from_dict(value: Mapping[str, Any]) -> GraphEnvelope:
    """Parse the public JSON envelope into immutable typed records.

    Raises KeyError/TypeError/ValueError for malformed input. Semantic graph
    checks belong to :func:`validate_graph`.
    """
    nodes = tuple(
        NodeInstance(
            node_id=str(item["node_id"]),
            type_id=str(item["type_id"]),
            version=str(item["version"]),
            config=dict(item.get("config", {})),
        )
        for item in value["nodes"]
    )
    edges = tuple(
        Edge(
            source=_port_ref(item["source"]),
            target=_port_ref(item["target"]),
        )
        for item in value["edges"]
    )
    external_contracts = tuple(
        ExternalInputContract(
            node_id=str(item["node_id"]),
            port=str(item["port"]),
            source_ref=str(item["source_ref"]),
            domain=item.get("domain"),
            provenance_guarantees=tuple(item.get("provenance_guarantees", ())),
            domain_guarantees=tuple(item.get("domain_guarantees", ())),
        )
        for item in value.get("external_input_contracts", ())
    )
    return GraphEnvelope(
        contract_version=str(value["contract_version"]),
        graph_id=str(value["graph_id"]),
        graph_revision=str(value["graph_revision"]),
        project_id=str(value["project_id"]),
        nodes=nodes,
        edges=edges,
        declared_inputs=tuple(_port_ref(item) for item in value.get("declared_inputs", ())),
        declared_outputs=tuple(_port_ref(item) for item in value.get("declared_outputs", ())),
        source=dict(value.get("source", {})),
        metadata=dict(value.get("metadata", {})),
        external_input_contracts=external_contracts,
    )
