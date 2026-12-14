from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from tessera_core.node_contract import validate_node_manifest


@pytest.fixture
def manifest():
    return {
        "contract_version": "1.0",
        "node": {
            "id": "structural.analysis.linear",
            "version": "1.0.0",
            "discipline": "structural",
            "category": "analysis",
            "description": "Linear static structural analysis",
            "implementation": {
                "adapter": "openseespy",
                "implementation_id": "tessera.structural.linear.v1",
            },
            "inputs": [
                {
                    "name": "model",
                    "data_type": "model",
                    "schema": {"id": "structural.model", "version": "1.0.0"},
                    "required": True,
                    "cardinality": "one",
                },
                {
                    "name": "load",
                    "data_type": "object",
                    "schema": {"id": "structural.load-case", "version": "1.0.0"},
                    "required": True,
                    "cardinality": "one",
                    "unit": "kN",
                    "dimension": "force",
                    "coordinate_system": "global",
                },
            ],
            "outputs": [
                {
                    "name": "results",
                    "data_type": "object",
                    "schema": {"id": "structural.analysis-results", "version": "1.0.0"},
                    "required": True,
                    "cardinality": "one",
                }
            ],
            "execution": {
                "execution_class": "solver",
                "determinism": "controlled",
                "cache_scope": "run",
                "requires_revision": True,
            },
            "assurance": {
                "admission_required": True,
                "independent_reference": True,
                "evidence_required": True,
            },
            "lifecycle": {"status": "experimental"},
        },
    }


def test_valid_manifest_is_accepted_and_detached(manifest):
    validated = validate_node_manifest(manifest)
    assert validated == manifest
    assert validated is not manifest
    assert validated["node"] is not manifest["node"]


def test_unknown_contract_version_fails_closed(manifest):
    manifest["contract_version"] = "2.0"
    with pytest.raises(ValueError, match="Unsupported node contract version"):
        validate_node_manifest(manifest)


def test_unknown_fields_are_rejected(manifest):
    manifest["node"]["unreviewed_execution_hook"] = "run arbitrary code"
    with pytest.raises(ValueError, match="unknown field"):
        validate_node_manifest(manifest)


def test_duplicate_input_ports_are_rejected(manifest):
    manifest["node"]["inputs"].append(deepcopy(manifest["node"]["inputs"][0]))
    with pytest.raises(ValueError, match="duplicate port"):
        validate_node_manifest(manifest)


def test_unit_requires_dimension(manifest):
    manifest["node"]["inputs"][1].pop("dimension")
    with pytest.raises(ValueError, match="dimension"):
        validate_node_manifest(manifest)


def test_invalid_semantic_version_is_rejected(manifest):
    manifest["node"]["version"] = "1.0"
    with pytest.raises(ValueError, match="semantic versioning"):
        validate_node_manifest(manifest)


def test_non_boolean_assurance_flag_is_rejected(manifest):
    manifest["node"]["assurance"]["evidence_required"] = "yes"
    with pytest.raises(ValueError, match="must be a boolean"):
        validate_node_manifest(manifest)


def test_schema_declares_strict_contract_and_expected_version():
    path = Path(__file__).parents[1] / "schemas" / "node-contract-1.0.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["additionalProperties"] is False
    assert schema["properties"]["contract_version"]["const"] == "1.0"


def test_reference_validator_and_json_schema_accept_same_valid_manifest(manifest):
    schema_path = Path(__file__).parents[1] / "schemas" / "node-contract-1.0.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(manifest)
    assert validate_node_manifest(manifest) == manifest


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(contract_version="2.0"),
        lambda m: m["node"].update(version="1.0"),
        lambda m: m["node"].update(unreviewed_field=True),
        lambda m: m["node"]["inputs"][1].pop("dimension"),
        lambda m: m["node"]["inputs"][0].update(cardinality="zero"),
        lambda m: m["node"]["execution"].update(cache_scope="forever"),
        lambda m: m["node"]["assurance"].update(evidence_required="yes"),
    ],
)
def test_reference_validator_and_json_schema_reject_same_invalid_manifests(manifest, mutate):
    schema_path = Path(__file__).parents[1] / "schemas" / "node-contract-1.0.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    candidate = deepcopy(manifest)
    mutate(candidate)
    with pytest.raises(ValueError):
        validate_node_manifest(candidate)
    assert not Draft202012Validator(schema).is_valid(candidate)
