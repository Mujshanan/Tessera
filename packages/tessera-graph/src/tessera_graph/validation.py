"""Deterministic semantic validation for canonical Tessera graph envelopes."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Mapping

from .models import ExternalInputContract, GraphEnvelope, NodeManifest, PortRef, PortSpec
from .registry import ManifestRegistry

SUPPORTED_CONTRACT_VERSION = "0.1"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: str
    message: str
    path: str
    severity: str = "error"


def _schema_type_matches(value: Any, expected: str) -> bool:
    checks = {
        "object": lambda v: isinstance(v, Mapping),
        "array": lambda v: isinstance(v, (list, tuple)),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }
    return checks.get(expected, lambda _: True)(value)


def _validate_config(config: Mapping[str, Any], schema: Mapping[str, Any], path: str,
                     diagnostics: list[Diagnostic]) -> None:
    """Validate the deliberately small JSON-Schema subset used in v0.1.

    Supported keywords: type, required, properties, enum, and
    additionalProperties=false. Unsupported keywords are not interpreted;
    production manifests should keep schemas within this documented subset.
    """
    expected_type = schema.get("type")
    if expected_type and not _schema_type_matches(config, expected_type):
        diagnostics.append(Diagnostic("CONFIG_TYPE", f"configuration must be {expected_type}", path))
        return
    for name in schema.get("required", ()):
        if name not in config:
            diagnostics.append(Diagnostic("CONFIG_REQUIRED", f"missing required setting '{name}'", f"{path}.{name}"))
    properties = schema.get("properties", {})
    for name, value in config.items():
        prop_path = f"{path}.{name}"
        if name not in properties:
            if schema.get("additionalProperties") is False:
                diagnostics.append(Diagnostic("CONFIG_UNKNOWN", f"unknown setting '{name}'", prop_path))
            continue
        spec = properties[name]
        prop_type = spec.get("type")
        if prop_type and not _schema_type_matches(value, prop_type):
            diagnostics.append(Diagnostic("CONFIG_TYPE", f"setting '{name}' must be {prop_type}", prop_path))
        if "enum" in spec and value not in spec["enum"]:
            diagnostics.append(Diagnostic("CONFIG_ENUM", f"setting '{name}' is not an allowed value", prop_path))


def _unique_ports(ports: tuple[PortSpec, ...], direction: str, node_path: str,
                  diagnostics: list[Diagnostic]) -> dict[str, PortSpec]:
    result: dict[str, PortSpec] = {}
    for port in ports:
        if not port.name or port.name in result:
            diagnostics.append(Diagnostic("MANIFEST_PORT_DUPLICATE",
                f"{direction} port name is empty or duplicated: '{port.name}'",
                f"{node_path}.{direction}"))
            continue
        if port.cardinality not in {"one", "optional-one", "many"}:
            diagnostics.append(Diagnostic("MANIFEST_CARDINALITY",
                f"unsupported cardinality '{port.cardinality}'", f"{node_path}.{direction}.{port.name}"))
        result[port.name] = port
    return result


def validate_graph(graph: GraphEnvelope, registry: ManifestRegistry) -> tuple[Diagnostic, ...]:
    """Return all detectable validation diagnostics in stable traversal order.

    This function validates graph structure only. It does not authorize a
    project, invoke a solver, certify results, or replace CAL admission.
    """
    out: list[Diagnostic] = []

    def add(code: str, message: str, path: str, severity: str = "error") -> None:
        out.append(Diagnostic(code, message, path, severity))

    if graph.contract_version != SUPPORTED_CONTRACT_VERSION:
        add("CONTRACT_VERSION_UNSUPPORTED",
            f"supported contract version is {SUPPORTED_CONTRACT_VERSION}, got {graph.contract_version}",
            "contract_version")
    for field_name in ("graph_id", "graph_revision", "project_id"):
        if not getattr(graph, field_name).strip():
            add("IDENTITY_REQUIRED", f"{field_name} must not be empty", field_name)
    for source_field in ("editor", "workflow_id", "workflow_revision", "imported_at"):
        value = graph.source.get(source_field)
        if not isinstance(value, str) or not value.strip():
            add("SOURCE_PROVENANCE_REQUIRED",
                f"source.{source_field} must be a non-empty string",
                f"source.{source_field}")

    nodes: dict[str, Any] = {}
    manifests: dict[str, NodeManifest] = {}
    inputs: dict[str, dict[str, PortSpec]] = {}
    outputs: dict[str, dict[str, PortSpec]] = {}

    for index, node in enumerate(graph.nodes):
        path = f"nodes[{index}]"
        if not node.node_id.strip():
            add("NODE_ID_REQUIRED", "node_id must not be empty", f"{path}.node_id")
        if node.node_id in nodes:
            add("NODE_ID_DUPLICATE", f"duplicate node id '{node.node_id}'", f"{path}.node_id")
            continue
        nodes[node.node_id] = node
        manifest = registry.resolve(node.type_id, node.version)
        if manifest is None:
            add("NODE_MANIFEST_UNRESOLVED",
                f"no enabled manifest for {node.type_id}@{node.version}", f"{path}.type_id")
            continue
        if manifest.lifecycle_status == "disabled":
            add("NODE_MANIFEST_DISABLED",
                f"{node.type_id}@{node.version} is disabled and cannot be used in a graph",
                f"{path}.type_id")
        elif manifest.lifecycle_status == "deprecated":
            replacement = (
                f"; replace with {manifest.replacement_type_id}@{manifest.replacement_version}"
                if manifest.replacement_type_id else ""
            )
            add("NODE_MANIFEST_DEPRECATED",
                f"{node.type_id}@{node.version} is deprecated (sunset {manifest.sunset_at}){replacement}",
                f"{path}.type_id", severity="warning")
        manifests[node.node_id] = manifest
        inputs[node.node_id] = _unique_ports(manifest.inputs, "inputs", path, out)
        outputs[node.node_id] = _unique_ports(manifest.outputs, "outputs", path, out)
        _validate_config(node.config, manifest.config_schema, f"{path}.config", out)

    incoming: dict[tuple[str, str], list[int]] = defaultdict(list)
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in nodes}
    indegree: dict[str, int] = {node_id: 0 for node_id in nodes}
    seen_edges: set[tuple[str, str, str, str]] = set()

    for index, edge in enumerate(graph.edges):
        path = f"edges[{index}]"
        key = (edge.source.node_id, edge.source.port, edge.target.node_id, edge.target.port)
        if key in seen_edges:
            add("EDGE_DUPLICATE", "duplicate edge", path)
            continue
        seen_edges.add(key)
        if edge.source.node_id not in nodes:
            add("EDGE_SOURCE_NODE_UNKNOWN", f"unknown source node '{edge.source.node_id}'", f"{path}.source")
            continue
        if edge.target.node_id not in nodes:
            add("EDGE_TARGET_NODE_UNKNOWN", f"unknown target node '{edge.target.node_id}'", f"{path}.target")
            continue
        source_port = outputs.get(edge.source.node_id, {}).get(edge.source.port)
        target_port = inputs.get(edge.target.node_id, {}).get(edge.target.port)
        if source_port is None:
            add("EDGE_SOURCE_PORT_UNKNOWN",
                f"unknown output port '{edge.source.port}'", f"{path}.source.port")
            continue
        if target_port is None:
            add("EDGE_TARGET_PORT_UNKNOWN",
                f"unknown input port '{edge.target.port}'", f"{path}.target.port")
            continue
        if source_port.data_type != target_port.data_type:
            add("EDGE_TYPE_MISMATCH",
                f"{source_port.data_type} cannot connect to {target_port.data_type}", path)
        if source_port.schema_version != target_port.schema_version:
            add("EDGE_SCHEMA_VERSION_MISMATCH",
                f"{source_port.schema_version} cannot connect to {target_port.schema_version}", path)
        if source_port.unit != target_port.unit:
            add("EDGE_UNIT_MISMATCH",
                f"unit mismatch ({source_port.unit!r} -> {target_port.unit!r}); add an explicit conversion node",
                path)
        if target_port.domain is not None and source_port.domain != target_port.domain:
            add("EDGE_DOMAIN_MISMATCH",
                f"domain mismatch ({source_port.domain!r} -> {target_port.domain!r})", path)
        missing_provenance = sorted(set(target_port.provenance_requirements) - set(source_port.provenance_guarantees))
        if missing_provenance:
            add("EDGE_PROVENANCE_UNSATISFIED",
                f"source does not guarantee required provenance: {', '.join(missing_provenance)}", path)
        missing_domain = sorted(set(target_port.domain_requirements) - set(source_port.domain_guarantees))
        if missing_domain:
            add("EDGE_DOMAIN_REQUIREMENT_UNSATISFIED",
                f"source does not guarantee required domain qualifiers: {', '.join(missing_domain)}", path)
        incoming[(edge.target.node_id, edge.target.port)].append(index)
        if edge.target.node_id not in adjacency[edge.source.node_id]:
            adjacency[edge.source.node_id].add(edge.target.node_id)
            indegree[edge.target.node_id] += 1

    external_inputs = {(ref.node_id, ref.port) for ref in graph.declared_inputs}
    if len(external_inputs) != len(graph.declared_inputs):
        add("DECLARED_INPUT_DUPLICATE", "declared input references must be unique", "declared_inputs")
    for ref in graph.declared_inputs:
        if ref.node_id not in nodes or ref.port not in inputs.get(ref.node_id, {}):
            add("DECLARED_INPUT_UNKNOWN", f"declared input {ref.node_id}.{ref.port} is not a known node input",
                "declared_inputs")
        elif incoming[(ref.node_id, ref.port)]:
            add("DECLARED_INPUT_ALREADY_CONNECTED",
                f"{ref.node_id}.{ref.port} is both externally declared and edge-connected",
                "declared_inputs")

    # External values need an explicit source/guarantee declaration too.
    # A bare declared_inputs reference must not bypass a port's lineage or
    # domain requirements merely because no graph edge is present.
    external_contracts: dict[tuple[str, str], ExternalInputContract] = {}
    for index, contract in enumerate(graph.external_input_contracts):
        key = (contract.node_id, contract.port)
        path = f"external_input_contracts[{index}]"
        if key in external_contracts:
            add("EXTERNAL_INPUT_CONTRACT_DUPLICATE",
                f"duplicate external input contract for {contract.node_id}.{contract.port}", path)
            continue
        external_contracts[key] = contract
        if key not in external_inputs:
            add("EXTERNAL_INPUT_CONTRACT_UNDECLARED",
                f"contract for {contract.node_id}.{contract.port} has no declared external input", path)
        if not isinstance(contract.source_ref, str) or not contract.source_ref.strip():
            add("EXTERNAL_INPUT_SOURCE_REQUIRED", "source_ref must be a non-empty string",
                f"{path}.source_ref")
        token_fields_valid = True
        for field_name in ("provenance_guarantees", "domain_guarantees"):
            tokens = getattr(contract, field_name)
            if (not isinstance(tokens, tuple)
                    or any(not isinstance(token, str) or not token.strip() for token in tokens)):
                add("EXTERNAL_INPUT_TOKENS_INVALID",
                    f"{field_name} must be a tuple of non-empty strings", f"{path}.{field_name}")
                token_fields_valid = False
            elif len(tokens) != len(set(tokens)):
                add("EXTERNAL_INPUT_TOKENS_DUPLICATE",
                    f"{field_name} must not contain duplicates", f"{path}.{field_name}")
        if contract.domain is not None and (
                not isinstance(contract.domain, str) or not contract.domain.strip()):
            add("EXTERNAL_INPUT_DOMAIN_INVALID", "domain must be null or a non-empty string",
                f"{path}.domain")
        port = inputs.get(contract.node_id, {}).get(contract.port)
        if port is None:
            continue
        if port.domain is not None and contract.domain != port.domain:
            add("EXTERNAL_INPUT_DOMAIN_MISMATCH",
                f"external input domain {contract.domain!r} does not match required {port.domain!r}",
                f"{path}.domain")
        if token_fields_valid:
            missing_provenance = sorted(
                set(port.provenance_requirements) - set(contract.provenance_guarantees)
            )
            if missing_provenance:
                add("EXTERNAL_INPUT_PROVENANCE_UNSATISFIED",
                    f"external source does not declare required provenance: {', '.join(missing_provenance)}",
                    path)
            missing_domain = sorted(set(port.domain_requirements) - set(contract.domain_guarantees))
            if missing_domain:
                add("EXTERNAL_INPUT_DOMAIN_REQUIREMENT_UNSATISFIED",
                    f"external source does not declare required domain qualifiers: {', '.join(missing_domain)}",
                    path)

    for key in sorted(external_inputs):
        if key not in external_contracts:
            add("EXTERNAL_INPUT_CONTRACT_REQUIRED",
                f"external input {key[0]}.{key[1]} requires a source and guarantee contract",
                "external_input_contracts")

    for index, ref in enumerate(graph.declared_outputs):
        if ref.node_id not in nodes or ref.port not in outputs.get(ref.node_id, {}):
            add("DECLARED_OUTPUT_UNKNOWN", f"declared output {ref.node_id}.{ref.port} is not a known node output",
                f"declared_outputs[{index}]")

    for node_id, manifest in manifests.items():
        for name, port in inputs.get(node_id, {}).items():
            count = len(incoming[(node_id, name)])
            externally_supplied = (node_id, name) in external_inputs
            if port.required and count == 0 and not externally_supplied:
                add("INPUT_REQUIRED_UNSATISFIED",
                    f"required input '{name}' has no incoming edge or declared external value",
                    f"nodes.{node_id}.inputs.{name}")
            if port.cardinality in {"one", "optional-one"} and count > 1:
                add("INPUT_CARDINALITY_EXCEEDED",
                    f"input '{name}' accepts at most one connection, got {count}",
                    f"nodes.{node_id}.inputs.{name}")

    # Kahn's algorithm: deterministic topological check; cycles are rejected in v0.1.
    queue = deque(sorted(node_id for node_id, degree in indegree.items() if degree == 0))
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for neighbor in sorted(adjacency[current]):
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)
    if visited != len(nodes):
        add("GRAPH_CYCLE", "cycles are not supported in graph contract v0.1", "edges")

    return tuple(out)
