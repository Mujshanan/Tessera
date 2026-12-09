"""Editor-facing structural node catalog derived from canonical manifests.

The catalog is descriptive metadata for a visual editor. It does not register
Dify runtime node types or grant permission to execute an engineering node.
"""
from __future__ import annotations

from typing import Any

from .manifests import manifest_digest, manifest_to_dict
from .registry import ManifestRegistry


def build_dify_node_catalog(registry: ManifestRegistry) -> dict[str, Any]:
    """Build a stable palette payload for an editor adapter.

    Only active manifests are offered for new authoring. Exact type/version
    identities, named ports, config schema and CAL/capability metadata are
    preserved. Runtime admission remains a separate Tessera responsibility.
    """
    nodes: list[dict[str, Any]] = []
    for manifest in registry.list_manifests(lifecycle_status="active"):
        if not manifest.category:
            continue
        nodes.append({
            "type_id": manifest.type_id,
            "version": manifest.version,
            "title": manifest.display_name or manifest.type_id,
            "description": manifest.description,
            "category": manifest.category,
            "inputs": [
                {
                    "name": port.name,
                    "data_type": port.data_type,
                    "schema_version": port.schema_version,
                    "unit": port.unit,
                    "cardinality": port.cardinality,
                    "required": port.required,
                    "domain": port.domain,
                    "provenance_requirements": list(port.provenance_requirements),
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
                    "domain": port.domain,
                    "provenance_guarantees": list(port.provenance_guarantees),
                    "domain_guarantees": list(port.domain_guarantees),
                }
                for port in manifest.outputs
            ],
            "config_schema": dict(manifest.config_schema),
            "execution_class": manifest.execution_class,
            "determinism_policy": manifest.determinism_policy,
            "required_capabilities": list(manifest.required_capabilities),
            "cal_policy": manifest.cal_policy,
            "manifest_sha256": manifest_digest(manifest),
        })

    categories: dict[str, list[str]] = {}
    for node in nodes:
        categories.setdefault(node["category"], []).append(node["type_id"])

    return {
        "catalog_contract_version": "0.1",
        "editor_adapter": "dify",
        "execution_enabled": False,
        "authority": "tessera-manifest-registry",
        "nodes": nodes,
        "categories": {key: sorted(value) for key, value in sorted(categories.items())},
    }
