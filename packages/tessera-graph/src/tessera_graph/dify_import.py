"""Strict Dify DSL importer for Tessera's canonical graph contract.

This adapter translates declarations only. It never executes Dify nodes or
engineering implementations, and it refuses any node without an explicit
Tessera manifest binding. Dify workflow exports remain untrusted source data.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from .models import Edge, ExternalInputContract, GraphEnvelope, NodeInstance, PortRef


class DifyImportError(ValueError):
    """Raised when a Dify workflow cannot be translated without guessing."""


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise DifyImportError(f"{path} must be an object")
    return value


def _string(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DifyImportError(f"{path} must be a non-empty string")
    return value


def _json_digest(value: Mapping[str, Any]) -> str:
    try:
        payload = json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise DifyImportError("Dify export must contain finite JSON-compatible values") from exc
    return hashlib.sha256(payload).hexdigest()


def _port_map(value: Any, path: str) -> dict[str, str]:
    raw = _mapping(value, path)
    result: dict[str, str] = {}
    for handle, port in raw.items():
        handle = _string(handle, f"{path} key")
        result[handle] = _string(port, f"{path}.{handle}")
    return result


def import_dify_workflow(
    workflow_export: Mapping[str, Any],
    *,
    project_id: str,
    graph_id: str,
    graph_revision: str,
    workflow_id: str,
    workflow_revision: str,
    imported_at: str,
    external_inputs: Sequence[Mapping[str, Any]] = (),
    declared_outputs: Sequence[Mapping[str, Any]] = (),
) -> GraphEnvelope:
    """Translate a Dify DSL export into a canonical Tessera graph envelope.

    Supported source shape is the Dify DSL workflow.graph.nodes/edges object.
    Every node must carry data.tessera_binding with an exact type_id, version,
    config, and explicit Dify-handle-to-Tessera-port maps named inputs/outputs.
    No Dify node type is inferred to be an engineering implementation.

    External input entries use Tessera's canonical fields: node_id, port,
    source_ref, optional domain, provenance_guarantees and domain_guarantees.
    Declared output entries use node_id and port.

    The returned graph still requires registry validation, authorization,
    compilation, runtime artifact resolution and CAL admission.
    """
    export = _mapping(workflow_export, "workflow_export")
    workflow = _mapping(export.get("workflow"), "workflow")
    graph = _mapping(workflow.get("graph"), "workflow.graph")
    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise DifyImportError("workflow.graph.nodes and workflow.graph.edges must be arrays")

    for name, value in (
        ("project_id", project_id), ("graph_id", graph_id),
        ("graph_revision", graph_revision), ("workflow_id", workflow_id),
        ("workflow_revision", workflow_revision), ("imported_at", imported_at),
    ):
        _string(value, name)

    nodes: list[NodeInstance] = []
    bindings: dict[str, dict[str, dict[str, str]]] = {}
    seen_ids: set[str] = set()

    for index, raw_node in enumerate(raw_nodes):
        path = f"workflow.graph.nodes[{index}]"
        node = _mapping(raw_node, path)
        dify_id = _string(node.get("id"), f"{path}.id")
        if dify_id in seen_ids:
            raise DifyImportError(f"duplicate Dify node id: {dify_id}")
        seen_ids.add(dify_id)
        data = _mapping(node.get("data"), f"{path}.data")
        binding = _mapping(data.get("tessera_binding"), f"{path}.data.tessera_binding")
        type_id = _string(binding.get("type_id"), f"{path}.data.tessera_binding.type_id")
        version = _string(binding.get("version"), f"{path}.data.tessera_binding.version")
        config = _mapping(binding.get("config", {}), f"{path}.data.tessera_binding.config")
        input_handles = _port_map(binding.get("inputs", {}), f"{path}.data.tessera_binding.inputs")
        output_handles = _port_map(binding.get("outputs", {}), f"{path}.data.tessera_binding.outputs")
        nodes.append(NodeInstance(
            node_id=f"dify:{dify_id}", type_id=type_id, version=version, config=dict(config),
        ))
        bindings[dify_id] = {"inputs": input_handles, "outputs": output_handles}

    if not nodes:
        raise DifyImportError("workflow graph must contain at least one explicitly bound node")

    edges: list[Edge] = []
    for index, raw_edge in enumerate(raw_edges):
        path = f"workflow.graph.edges[{index}]"
        edge = _mapping(raw_edge, path)
        source_id = _string(edge.get("source"), f"{path}.source")
        target_id = _string(edge.get("target"), f"{path}.target")
        if source_id not in bindings or target_id not in bindings:
            raise DifyImportError(f"{path} references an unknown node")
        source_handle = _string(edge.get("sourceHandle"), f"{path}.sourceHandle")
        target_handle = _string(edge.get("targetHandle"), f"{path}.targetHandle")
        source_port = bindings[source_id]["outputs"].get(source_handle)
        target_port = bindings[target_id]["inputs"].get(target_handle)
        if source_port is None:
            raise DifyImportError(f"{path}.sourceHandle '{source_handle}' has no explicit Tessera output mapping")
        if target_port is None:
            raise DifyImportError(f"{path}.targetHandle '{target_handle}' has no explicit Tessera input mapping")
        edges.append(Edge(
            source=PortRef(node_id=f"dify:{source_id}", port=source_port),
            target=PortRef(node_id=f"dify:{target_id}", port=target_port),
        ))

    external_contracts: list[ExternalInputContract] = []
    for index, raw_contract in enumerate(external_inputs):
        path = f"external_inputs[{index}]"
        item = _mapping(raw_contract, path)
        dify_node_id = _string(item.get("node_id"), f"{path}.node_id")
        if dify_node_id not in bindings:
            raise DifyImportError(f"{path} references an unknown Dify node")
        external_contracts.append(ExternalInputContract(
            node_id=f"dify:{dify_node_id}",
            port=_string(item.get("port"), f"{path}.port"),
            source_ref=_string(item.get("source_ref"), f"{path}.source_ref"),
            domain=item.get("domain"),
            provenance_guarantees=tuple(item.get("provenance_guarantees", ())),
            domain_guarantees=tuple(item.get("domain_guarantees", ())),
        ))

    output_refs: list[PortRef] = []
    for index, raw_output in enumerate(declared_outputs):
        path = f"declared_outputs[{index}]"
        item = _mapping(raw_output, path)
        dify_node_id = _string(item.get("node_id"), f"{path}.node_id")
        if dify_node_id not in bindings:
            raise DifyImportError(f"{path} references an unknown Dify node")
        output_refs.append(PortRef(
            node_id=f"dify:{dify_node_id}",
            port=_string(item.get("port"), f"{path}.port"),
        ))

    source = {
        "editor": "dify",
        "workflow_id": workflow_id,
        "workflow_revision": workflow_revision,
        "imported_at": imported_at,
        "source_sha256": _json_digest(export),
    }
    metadata = {
        "source_node_ids": sorted(seen_ids),
        "source_graph_layout": {
            "viewport": graph.get("viewport"),
            "nodes": [
                {
                    "id": node.get("id"),
                    "position": node.get("position"),
                    "width": node.get("width"),
                    "height": node.get("height"),
                }
                for node in raw_nodes
            ],
        },
        "importer": "tessera-graph.dify-importer",
        "importer_contract_version": "0.1",
        "execution_enabled": False,
    }
    return GraphEnvelope(
        contract_version="0.1",
        graph_id=graph_id,
        graph_revision=graph_revision,
        project_id=project_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
        declared_inputs=tuple(PortRef(item.node_id, item.port) for item in external_contracts),
        declared_outputs=tuple(output_refs),
        source=source,
        metadata=metadata,
        external_input_contracts=tuple(external_contracts),
    )
