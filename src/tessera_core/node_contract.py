"""Validation for the versioned, discipline-neutral Tessera node manifest.

Manifests describe trusted host-registered implementations. They never carry
executable code and are not, by themselves, authorization to execute a node.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

NODE_CONTRACT_VERSION = "1.0"
_NODE_ID = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_SEMVER = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)

_ROOT_KEYS = {"contract_version", "node"}
_NODE_KEYS = {
    "id", "version", "discipline", "category", "description",
    "implementation", "inputs", "outputs", "execution", "assurance",
    "lifecycle",
}
_PORT_KEYS = {
    "name", "data_type", "schema", "required", "cardinality",
    "unit", "dimension", "coordinate_system", "constraints",
}


def _object(value: Any, path: str, required: set[str], allowed: set[str]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{path} must be an object")
    missing = required - set(value)
    unknown = set(value) - allowed
    if missing:
        raise ValueError(f"{path} missing required field(s): {sorted(missing)}")
    if unknown:
        raise ValueError(f"{path} contains unknown field(s): {sorted(unknown)}")
    return value


def _nonempty_string(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path} must be a non-empty string")
    return value


def _boolean(value: Any, path: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{path} must be a boolean")
    return value


def _validate_port(port: Any, path: str) -> None:
    required = {"name", "data_type", "schema", "required", "cardinality"}
    p = _object(port, path, required, _PORT_KEYS)
    _nonempty_string(p["name"], f"{path}.name")
    if not isinstance(p["data_type"], str) or p["data_type"] not in {
        "number", "integer", "string", "boolean", "object", "array", "model", "document"
    }:
        raise ValueError(f"{path}.data_type is unsupported")
    _boolean(p["required"], f"{path}.required")
    if not isinstance(p["cardinality"], str) or p["cardinality"] not in {"one", "optional-one", "many"}:
        raise ValueError(f"{path}.cardinality is unsupported")

    schema = _object(p["schema"], f"{path}.schema", {"id", "version"}, {"id", "version"})
    _nonempty_string(schema["id"], f"{path}.schema.id")
    if not _SEMVER.fullmatch(_nonempty_string(schema["version"], f"{path}.schema.version")):
        raise ValueError(f"{path}.schema.version must be semantic versioning")

    if "unit" in p:
        _nonempty_string(p["unit"], f"{path}.unit")
        if "dimension" not in p:
            raise ValueError(f"{path}.dimension is required when unit is declared")
    if "dimension" in p:
        _nonempty_string(p["dimension"], f"{path}.dimension")
    if "coordinate_system" in p:
        _nonempty_string(p["coordinate_system"], f"{path}.coordinate_system")
    if "constraints" in p and not isinstance(p["constraints"], Mapping):
        raise ValueError(f"{path}.constraints must be an object")


def validate_node_manifest(manifest: Any) -> dict[str, Any]:
    """Validate a Node Contract 1.0 manifest and return a plain dictionary.

    This validator intentionally implements the stable contract subset rather
    than executing JSON Schema or importing an engineering solver.
    """
    root = _object(manifest, "$", _ROOT_KEYS, _ROOT_KEYS)
    if root["contract_version"] != NODE_CONTRACT_VERSION:
        raise ValueError(f"Unsupported node contract version: {root['contract_version']!r}")

    node = _object(root["node"], "$.node", _NODE_KEYS, _NODE_KEYS)
    node_id = _nonempty_string(node["id"], "$.node.id")
    if not _NODE_ID.fullmatch(node_id):
        raise ValueError("$.node.id has invalid identifier syntax")
    version = _nonempty_string(node["version"], "$.node.version")
    if not _SEMVER.fullmatch(version):
        raise ValueError("$.node.version must be semantic versioning")
    for field in ("discipline", "category", "description"):
        _nonempty_string(node[field], f"$.node.{field}")

    implementation = _object(
        node["implementation"], "$.node.implementation",
        {"adapter", "implementation_id"}, {"adapter", "implementation_id"},
    )
    for field in ("adapter", "implementation_id"):
        _nonempty_string(implementation[field], f"$.node.implementation.{field}")

    for direction in ("inputs", "outputs"):
        ports = node[direction]
        if not isinstance(ports, list):
            raise ValueError(f"$.node.{direction} must be an array")
        names: set[str] = set()
        for index, port in enumerate(ports):
            _validate_port(port, f"$.node.{direction}[{index}]")
            name = port["name"]
            if name in names:
                raise ValueError(f"$.node.{direction} contains duplicate port: {name}")
            names.add(name)

    execution = _object(
        node["execution"], "$.node.execution",
        {"execution_class", "determinism", "cache_scope", "requires_revision"},
        {"execution_class", "determinism", "cache_scope", "requires_revision"},
    )
    if not isinstance(execution["execution_class"], str) or execution["execution_class"] not in {"pure", "io", "solver", "external"}:
        raise ValueError("$.node.execution.execution_class is unsupported")
    if not isinstance(execution["determinism"], str) or execution["determinism"] not in {"deterministic", "seeded", "controlled", "nondeterministic"}:
        raise ValueError("$.node.execution.determinism is unsupported")
    if not isinstance(execution["cache_scope"], str) or execution["cache_scope"] not in {"none", "run", "revision", "project", "shared"}:
        raise ValueError("$.node.execution.cache_scope is unsupported")
    _boolean(execution["requires_revision"], "$.node.execution.requires_revision")

    assurance = _object(
        node["assurance"], "$.node.assurance",
        {"admission_required", "independent_reference", "evidence_required"},
        {"admission_required", "independent_reference", "evidence_required"},
    )
    for field in ("admission_required", "independent_reference", "evidence_required"):
        _boolean(assurance[field], f"$.node.assurance.{field}")

    lifecycle = _object(
        node["lifecycle"], "$.node.lifecycle", {"status"}, {"status"}
    )
    if not isinstance(lifecycle["status"], str) or lifecycle["status"] not in {"experimental", "active", "deprecated", "disabled"}:
        raise ValueError("$.node.lifecycle.status is unsupported")

    # Return a detached JSON-compatible structure; callers must still bind the
    # implementation_id to an allow-listed host implementation before running.
    import json
    return json.loads(json.dumps(manifest, allow_nan=False))
