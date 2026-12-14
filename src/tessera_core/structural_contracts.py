"""Versioned SI contracts for the M3 structural node library.

These contracts describe the public boundary of each node. They are deliberately
separate from solver implementation details so graph editors, adapters and tests
can consume the same unit and type declarations.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping

CONTRACT_SCHEMA = "TESSERA-NODE-CONTRACTS-0.1"

@dataclass(frozen=True)
class FieldContract:
    data_type: str
    domain: str
    unit: str | None = None
    required: bool = True
    positive: bool = False

@dataclass(frozen=True)
class NodeContract:
    node_type: str
    version: str
    implementation_ref: str
    inputs: Mapping[str, FieldContract]
    outputs: Mapping[str, FieldContract]

def F(data_type: str, domain: str, unit: str | None = None,
      *, positive: bool = False) -> FieldContract:
    return FieldContract(data_type, domain, unit, True, positive)

OBJECT = lambda domain: F("object", domain)
STRING = lambda domain: F("string", domain)

NODE_CONTRACTS: dict[str, NodeContract] = {
    "project.revision.resolve": NodeContract(
        "project.revision.resolve", "1", "tessera.project.revision-resolver/1",
        {"revision_id": STRING("immutable-revision-id"),
         "run_id": STRING("execution-id")},
        {"context": OBJECT("project-execution-context")}),
    "structural.model.generate": NodeContract(
        "structural.model.generate", "1", "tessera.structural.truss-model/1",
        {"context": OBJECT("project-execution-context")},
        {"model_bundle": OBJECT("structural-model-bundle")}),
    "cal.execution.admit": NodeContract(
        "cal.execution.admit", "1", "tessera.cal.execution-admission/1",
        {"context": OBJECT("project-execution-context"),
         "model_bundle": OBJECT("structural-model-bundle")},
        {"admission": OBJECT("cal-admission")}),
    "structural.solver.openseespy": NodeContract(
        "structural.solver.openseespy", "1", "tessera.solver.openseespy-truss/1",
        {"model_bundle": OBJECT("structural-model-bundle"),
         "admission": OBJECT("cal-admission")},
        {"solver_result": OBJECT("solver-result")}),
    "structural.reference.direct-stiffness": NodeContract(
        "structural.reference.direct-stiffness", "1",
        "tessera.reference.direct-stiffness/1",
        {"model_bundle": OBJECT("structural-model-bundle"),
         "admission": OBJECT("cal-admission")},
        {"reference_result": OBJECT("independent-reference")}),
    "structural.quantity.gross-steel": NodeContract(
        "structural.quantity.gross-steel", "1", "tessera.quantity.gross-steel/1",
        {"model_bundle": OBJECT("structural-model-bundle")},
        {"quantities": OBJECT("quantity-takeoff")}),
    "cal.structural.verify": NodeContract(
        "cal.structural.verify", "1", "tessera.cal.structural-reconciliation/1",
        {"context": OBJECT("project-execution-context"),
         "model_bundle": OBJECT("structural-model-bundle"),
         "admission": OBJECT("cal-admission"),
         "solver_result": OBJECT("solver-result"),
         "reference_result": OBJECT("independent-reference")},
        {"verification": OBJECT("cal-verification")}),
    "evidence.execution.create": NodeContract(
        "evidence.execution.create", "1", "tessera.evidence.execution-record/1",
        {"context": OBJECT("project-execution-context"),
         "model_bundle": OBJECT("structural-model-bundle"),
         "solver_result": OBJECT("solver-result"),
         "reference_result": OBJECT("independent-reference"),
         "quantities": OBJECT("quantity-takeoff"),
         "verification": OBJECT("cal-verification")},
        {"evidence": OBJECT("revision-bound-evidence")}),
    "engineering.review.report": NodeContract(
        "engineering.review.report", "1", "tessera.engineering.review-report/1",
        {"context": OBJECT("project-execution-context"),
         "quantities": OBJECT("quantity-takeoff"),
         "verification": OBJECT("cal-verification"),
         "evidence": OBJECT("revision-bound-evidence")},
        {"report": OBJECT("engineering-review-report")}),
}

# Engineering input fields are SI-only at the canonical project boundary.
TRUSS_STRUCTURE_FIELDS = {
    "span_m": F("number", "length", "m", positive=True),
    "rise_m": F("number", "length", "m", positive=True),
    "area_m2": F("number", "area", "m^2", positive=True),
    "elastic_modulus_pa": F("number", "stress", "Pa", positive=True),
    "steel_density_kg_m3": F("number", "density", "kg/m^3", positive=True),
}
TRUSS_LOAD_FIELDS = {
    "load_N": F("number", "force", "N", positive=True),
    "load_node": F("integer", "node-index"),
    "direction": STRING("global-axis-direction"),
}

_UNIT_FACTORS = {
    ("length", "m"): 1.0, ("length", "mm"): 1e-3,
    ("area", "m^2"): 1.0, ("area", "mm^2"): 1e-6,
    ("stress", "Pa"): 1.0, ("stress", "MPa"): 1e6,
    ("stress", "GPa"): 1e9,
    ("force", "N"): 1.0, ("force", "kN"): 1e3,
    ("density", "kg/m^3"): 1.0,
}

def convert_to_canonical(value: float, domain: str, unit: str) -> float:
    """Convert a supported input unit to the canonical SI unit for its domain."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("quantity must be a real number, not a boolean")
    if not math.isfinite(value):
        raise ValueError("quantity must be finite")
    try:
        factor = _UNIT_FACTORS[(domain, unit)]
    except KeyError as exc:
        raise ValueError(f"unsupported unit {unit!r} for domain {domain!r}") from exc
    converted = float(value) * factor
    if not math.isfinite(converted):
        raise ValueError("converted quantity is not finite")
    return converted

def validate_fields(payload: Mapping[str, Any], fields: Mapping[str, FieldContract],
                    *, exact: bool = True) -> None:
    if not isinstance(payload, Mapping):
        raise TypeError("payload must be a mapping")
    expected = set(fields)
    actual = set(payload)
    if exact and actual != expected:
        raise ValueError(
            f"field set mismatch: missing={sorted(expected-actual)}, "
            f"unexpected={sorted(actual-expected)}"
        )
    for name, contract in fields.items():
        if name not in payload:
            if contract.required:
                raise ValueError(f"missing required field {name}")
            continue
        value = payload[name]
        if contract.data_type == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be numeric")
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
            if contract.positive and value <= 0:
                raise ValueError(f"{name} must be positive")
        elif contract.data_type == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        elif contract.data_type == "string":
            if not isinstance(value, str) or not value.strip():
                raise TypeError(f"{name} must be a non-empty string")
        elif contract.data_type == "object":
            if not isinstance(value, Mapping):
                raise TypeError(f"{name} must be a mapping")
        else:
            raise ValueError(f"unknown contract data type {contract.data_type!r}")

def validate_truss_inputs(structure: Mapping[str, Any],
                          load_case: Mapping[str, Any]) -> None:
    validate_fields(structure, TRUSS_STRUCTURE_FIELDS)
    validate_fields(load_case, TRUSS_LOAD_FIELDS)
    if load_case["load_node"] != 3:
        raise ValueError("load_node must be apex node 3 in M3 truss schema")
    if load_case["direction"] != "GLOBAL_Y_NEGATIVE":
        raise ValueError("unsupported M3 truss load direction")


def contract_registry_payload() -> dict[str, Any]:
    """Return the canonical, JSON-compatible semantic node-contract catalogue."""
    from dataclasses import asdict

    return {
        "schema": CONTRACT_SCHEMA,
        "nodes": {
            node_id: asdict(contract)
            for node_id, contract in sorted(NODE_CONTRACTS.items())
        },
        "project_fields": {
            "structure": {
                name: asdict(field) for name, field in sorted(TRUSS_STRUCTURE_FIELDS.items())
            },
            "load_case": {
                name: asdict(field) for name, field in sorted(TRUSS_LOAD_FIELDS.items())
            },
        },
    }


def contract_registry_fingerprint() -> str:
    """SHA-256 of the canonical semantic node-contract catalogue."""
    import hashlib
    import json

    encoded = json.dumps(
        contract_registry_payload(), sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def classify_evidence_contract(
    record: Mapping[str, Any],
    *,
    expected_graph_fingerprint: str | None = None,
    evidence_link_fingerprint: str | None = None,
    known_registry_fingerprints: Mapping[str, set[str]] | None = None,
) -> dict[str, Any]:
    """Verify evidence integrity and classify its node-contract provenance.

    Only the current registry is trusted by default. Historical registries must
    be explicitly supplied by a trusted, version-controlled registry archive;
    an unknown fingerprint is never silently treated as compatible.
    """
    from tessera_core.assurance import verify_evidence_record

    if not isinstance(record, Mapping):
        return {"status": "INVALID_EVIDENCE", "reason": "EVIDENCE_NOT_MAPPING"}
    if not verify_evidence_record(record):
        return {"status": "INVALID_EVIDENCE", "reason": "INTEGRITY_HASH_MISMATCH"}

    context = record.get("context_fingerprints")
    if not isinstance(context, Mapping):
        return {"status": "INVALID_EVIDENCE", "reason": "CONTEXT_FINGERPRINTS_MISSING"}
    linked = record.get("integrity_sha256")
    if evidence_link_fingerprint is not None and linked != evidence_link_fingerprint:
        return {"status": "INVALID_EVIDENCE", "reason": "EVIDENCE_LINK_HASH_MISMATCH"}

    graph_fp = context.get("graph")
    if not isinstance(graph_fp, str) or len(graph_fp) != 64:
        return {"status": "INVALID_EVIDENCE", "reason": "GRAPH_FINGERPRINT_MISSING"}
    if expected_graph_fingerprint is not None and graph_fp != expected_graph_fingerprint:
        return {
            "status": "GRAPH_MISMATCH", "reason": "GRAPH_FINGERPRINT_MISMATCH",
            "graph_fingerprint": graph_fp,
        }

    schema = context.get("node_contract_schema")
    contract_fp = context.get("node_contracts")
    if not isinstance(schema, str) or not schema:
        return {"status": "UNKNOWN_CONTRACT", "reason": "CONTRACT_SCHEMA_MISSING"}
    if not isinstance(contract_fp, str) or len(contract_fp) != 64:
        return {"status": "UNKNOWN_CONTRACT", "reason": "CONTRACT_FINGERPRINT_MISSING"}

    trusted = dict(known_registry_fingerprints or {})
    trusted.setdefault(CONTRACT_SCHEMA, set())
    trusted[CONTRACT_SCHEMA] = set(trusted[CONTRACT_SCHEMA]) | {
        contract_registry_fingerprint()
    }
    if contract_fp not in trusted.get(schema, set()):
        return {
            "status": "UNKNOWN_CONTRACT",
            "reason": "CONTRACT_REGISTRY_NOT_AVAILABLE",
            "contract_schema": schema,
            "contract_fingerprint": contract_fp,
        }
    if schema == CONTRACT_SCHEMA and contract_fp == contract_registry_fingerprint():
        return {
            "status": "VALID_CURRENT_CONTRACT",
            "reason": None,
            "contract_schema": schema,
            "contract_fingerprint": contract_fp,
            "graph_fingerprint": graph_fp,
        }
    return {
        "status": "VALID_HISTORICAL_CONTRACT",
        "reason": "CONTRACT_DIFFERS_FROM_CURRENT",
        "contract_schema": schema,
        "contract_fingerprint": contract_fp,
        "graph_fingerprint": graph_fp,
    }


def load_and_classify_execution_evidence(
    version_store: Any,
    execution_id: str,
    *,
    expected_graph_fingerprint: str | None = None,
    known_registry_fingerprints: Mapping[str, set[str]] | None = None,
) -> list[dict[str, Any]]:
    """Reload persisted evidence and classify its contract provenance.

    Legacy links created before evidence-payload persistence are returned as
    LEGACY_HASH_ONLY; their integrity and contract provenance cannot be
    independently revalidated from the local store.
    """
    stored_items = version_store.get_execution_evidence(execution_id)
    classified = []
    for item in stored_items:
        record = item.get("record")
        if record is None:
            classification = {
                "status": "LEGACY_HASH_ONLY",
                "reason": "EVIDENCE_PAYLOAD_NOT_PERSISTED",
            }
        else:
            expected_fingerprints = item.get("execution_fingerprints")
            supplied_fingerprints = record.get("execution_fingerprints")
            if not isinstance(supplied_fingerprints, Mapping):
                classification = {
                    "status": "INCOMPLETE_EXECUTION_BINDING",
                    "reason": "EXECUTION_FINGERPRINTS_NOT_PERSISTED",
                }
            elif dict(supplied_fingerprints) != dict(expected_fingerprints or {}):
                classification = {
                    "status": "INVALID_EVIDENCE",
                    "reason": "EXECUTION_FINGERPRINT_MISMATCH",
                }
            else:
                classification = classify_evidence_contract(
                    record,
                    expected_graph_fingerprint=expected_graph_fingerprint,
                    evidence_link_fingerprint=item["evidence_fingerprint"],
                    known_registry_fingerprints=known_registry_fingerprints,
                )
        classified.append({**item, "contract_classification": classification})
    return classified
