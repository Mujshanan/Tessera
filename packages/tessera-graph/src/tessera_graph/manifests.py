"""Canonical node-manifest serialization and fingerprints.

The digest is SHA-256 over canonical UTF-8 JSON. It identifies the complete
manifest contract, not an implementation binary or execution result.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from .models import NodeManifest, PortSpec


def manifest_to_dict(manifest: NodeManifest) -> dict[str, Any]:
    """Return the complete, JSON-compatible public representation."""
    return {
        "type_id": manifest.type_id,
        "version": manifest.version,
        "inputs": [
            {
                "name": port.name,
                "data_type": port.data_type,
                "schema_version": port.schema_version,
                "unit": port.unit,
                "cardinality": port.cardinality,
                "required": port.required,
                "domain": port.domain,
                "provenance_guarantees": list(port.provenance_guarantees),
                "provenance_requirements": list(port.provenance_requirements),
                "domain_guarantees": list(port.domain_guarantees),
                "domain_requirements": list(port.domain_requirements),
            }
            for port in manifest.inputs
        ],
        "outputs": [
            {
                "name": port.name,
                "data_type": port.data_type,
                "schema_version": port.schema_version,
                "unit": port.unit,
                "cardinality": port.cardinality,
                "required": port.required,
                "domain": port.domain,
                "provenance_guarantees": list(port.provenance_guarantees),
                "provenance_requirements": list(port.provenance_requirements),
                "domain_guarantees": list(port.domain_guarantees),
                "domain_requirements": list(port.domain_requirements),
            }
            for port in manifest.outputs
        ],
        "config_schema": dict(manifest.config_schema),
        "execution_class": manifest.execution_class,
        "determinism_policy": manifest.determinism_policy,
        "required_capabilities": list(manifest.required_capabilities),
        "cal_policy": manifest.cal_policy,
        "implementation_ref": manifest.implementation_ref,
        "display_name": manifest.display_name,
        "description": manifest.description,
        "category": manifest.category,
        "lifecycle_status": manifest.lifecycle_status,
        "replacement_type_id": manifest.replacement_type_id,
        "replacement_version": manifest.replacement_version,
        "sunset_at": manifest.sunset_at,
    }


def manifest_from_dict(value: Mapping[str, Any]) -> NodeManifest:
    """Reconstruct a manifest from its JSON-like mapping."""
    def ports(name: str) -> tuple[PortSpec, ...]:
        raw_ports = value.get(name, ())
        if not isinstance(raw_ports, (list, tuple)):
            raise TypeError(f"{name} must be an array")
        return tuple(
            PortSpec(
                name=str(item["name"]),
                data_type=str(item["data_type"]),
                schema_version=str(item.get("schema_version", "1")),
                unit=item.get("unit"),
                cardinality=str(item.get("cardinality", "one")),
                required=item.get("required", True),
                domain=item.get("domain"),
                provenance_guarantees=tuple(item.get("provenance_guarantees", ())),
                provenance_requirements=tuple(item.get("provenance_requirements", ())),
                domain_guarantees=tuple(item.get("domain_guarantees", ())),
                domain_requirements=tuple(item.get("domain_requirements", ())),
            )
            for item in raw_ports
        )

    capabilities = value.get("required_capabilities", ())
    if not isinstance(capabilities, (list, tuple)):
        raise TypeError("required_capabilities must be an array")
    schema = value.get("config_schema", {})
    if not isinstance(schema, Mapping):
        raise TypeError("config_schema must be an object")
    return NodeManifest(
        type_id=str(value["type_id"]),
        version=str(value["version"]),
        inputs=ports("inputs"),
        outputs=ports("outputs"),
        config_schema=dict(schema),
        execution_class=str(value.get("execution_class", "pure")),
        determinism_policy=str(value.get("determinism_policy", "deterministic")),
        required_capabilities=tuple(str(item) for item in capabilities),
        cal_policy=str(value.get("cal_policy", "required")),
        implementation_ref=str(value.get("implementation_ref", "unbound")),
        display_name=value.get("display_name"),
        description=str(value.get("description", "")),
        category=value.get("category"),
        lifecycle_status=str(value.get("lifecycle_status", "active")),
        replacement_type_id=value.get("replacement_type_id"),
        replacement_version=value.get("replacement_version"),
        sunset_at=value.get("sunset_at"),
    )


def canonical_manifest_json(manifest: NodeManifest) -> str:
    """Serialize with stable key ordering and compact separators."""
    return json.dumps(
        manifest_to_dict(manifest),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def manifest_digest(manifest: NodeManifest) -> str:
    """Return the lowercase SHA-256 hex digest of the canonical manifest."""
    payload = canonical_manifest_json(manifest).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def validate_manifest(manifest: NodeManifest) -> tuple[str, ...]:
    """Return stable validation errors; an empty tuple means structurally valid."""
    errors: list[str] = []
    if not isinstance(manifest.type_id, str) or not manifest.type_id.strip():
        errors.append("type_id must be a non-empty string")
    if not isinstance(manifest.version, str) or not manifest.version.strip():
        errors.append("version must be a non-empty string")
    if manifest.display_name is not None and (
            not isinstance(manifest.display_name, str) or not manifest.display_name.strip()):
        errors.append("display_name must be null or a non-empty string")
    if not isinstance(manifest.description, str):
        errors.append("description must be a string")
    allowed_categories = {
        "import", "transform", "analysis", "verification", "optimization",
        "reporting", "integration", "human-review", "utility",
    }
    if manifest.category is not None and (
            not isinstance(manifest.category, str) or manifest.category not in allowed_categories):
        errors.append(f"category is unsupported: {manifest.category!r}")
    if (not isinstance(manifest.lifecycle_status, str)
            or manifest.lifecycle_status not in {"active", "deprecated", "disabled"}):
        errors.append(f"lifecycle_status is unsupported: {manifest.lifecycle_status!r}")
    replacement_values = (manifest.replacement_type_id, manifest.replacement_version)
    if (replacement_values[0] is None) != (replacement_values[1] is None):
        errors.append("replacement_type_id and replacement_version must be supplied together")
    for field_name in ("replacement_type_id", "replacement_version"):
        field_value = getattr(manifest, field_name)
        if field_value is not None and (
                not isinstance(field_value, str) or not field_value.strip()):
            errors.append(f"{field_name} must be null or a non-empty string")
    if manifest.lifecycle_status == "deprecated":
        if not isinstance(manifest.sunset_at, str) or not manifest.sunset_at.strip():
            errors.append("deprecated manifests require sunset_at (ISO date)")
        else:
            try:
                from datetime import date
                if date.fromisoformat(manifest.sunset_at).isoformat() != manifest.sunset_at:
                    raise ValueError
            except ValueError:
                errors.append("sunset_at must be an ISO date (YYYY-MM-DD)")
    elif manifest.sunset_at is not None:
        errors.append("sunset_at is only valid for deprecated manifests")

    for direction in ("inputs", "outputs"):
        seen: set[str] = set()
        for index, port in enumerate(getattr(manifest, direction)):
            prefix = f"{direction}[{index}]"
            if not isinstance(port.name, str) or not port.name.strip():
                errors.append(f"{prefix}.name must be non-empty")
            elif port.name in seen:
                errors.append(f"{prefix}.name is duplicated: {port.name}")
            seen.add(port.name)
            for field_name in ("data_type", "schema_version"):
                field_value = getattr(port, field_name)
                if not isinstance(field_value, str) or not field_value.strip():
                    errors.append(f"{prefix}.{field_name} must be non-empty")
            if port.cardinality not in {"one", "optional-one", "many"}:
                errors.append(f"{prefix}.cardinality is unsupported: {port.cardinality}")
            if not isinstance(port.required, bool):
                errors.append(f"{prefix}.required must be boolean")
            if port.unit is not None and (not isinstance(port.unit, str) or not port.unit.strip()):
                errors.append(f"{prefix}.unit must be null or a non-empty string")
            if port.domain is not None and (not isinstance(port.domain, str) or not port.domain.strip()):
                errors.append(f"{prefix}.domain must be null or a non-empty string")
            for field_name in ("provenance_guarantees", "provenance_requirements",
                               "domain_guarantees", "domain_requirements"):
                tokens = getattr(port, field_name)
                if not isinstance(tokens, tuple) or any(not isinstance(x, str) or not x.strip() for x in tokens):
                    errors.append(f"{prefix}.{field_name} must be a tuple of non-empty strings")
                elif len(tokens) != len(set(tokens)):
                    errors.append(f"{prefix}.{field_name} must not contain duplicates")
            if direction == "inputs" and port.provenance_guarantees:
                errors.append(f"{prefix}.provenance_guarantees is output-only")
            if direction == "outputs" and port.provenance_requirements:
                errors.append(f"{prefix}.provenance_requirements is input-only")
            if direction == "inputs" and port.domain_guarantees:
                errors.append(f"{prefix}.domain_guarantees is output-only")
            if direction == "outputs" and port.domain_requirements:
                errors.append(f"{prefix}.domain_requirements is input-only")

    schema = manifest.config_schema
    if not isinstance(schema, Mapping):
        errors.append("config_schema must be an object")
    elif schema:
        allowed = {"type", "required", "properties", "additionalProperties"}
        unknown = sorted(set(schema) - allowed)
        if unknown:
            errors.append(f"config_schema has unsupported keywords: {', '.join(map(str, unknown))}")
        if schema.get("type") != "object":
            errors.append("config_schema.type must be 'object'")
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        if not isinstance(required, (list, tuple)) or any(not isinstance(x, str) for x in required):
            errors.append("config_schema.required must be an array of strings")
            required = []
        if not isinstance(properties, Mapping):
            errors.append("config_schema.properties must be an object")
            properties = {}
        for name in required:
            if name not in properties:
                errors.append(f"config_schema.required references unknown property: {name}")
        for name, spec in properties.items():
            if not isinstance(name, str) or not name:
                errors.append("config_schema property names must be non-empty strings")
                continue
            if not isinstance(spec, Mapping):
                errors.append(f"config_schema.properties.{name} must be an object")
                continue
            prop_unknown = sorted(set(spec) - {"type", "enum"})
            if prop_unknown:
                errors.append(
                    f"config_schema.properties.{name} has unsupported keywords: "
                    f"{', '.join(map(str, prop_unknown))}"
                )
            if spec.get("type") not in {
                "object", "array", "string", "integer", "number", "boolean", "null", None
            }:
                errors.append(f"config_schema.properties.{name}.type is unsupported")
            if "enum" in spec and not isinstance(spec["enum"], (list, tuple)):
                errors.append(f"config_schema.properties.{name}.enum must be an array")
        if "additionalProperties" in schema and not isinstance(schema["additionalProperties"], bool):
            errors.append("config_schema.additionalProperties must be boolean")

    try:
        canonical_manifest_json(manifest)
    except (TypeError, ValueError):
        errors.append("manifest must contain only finite JSON-compatible values")
    return tuple(errors)
