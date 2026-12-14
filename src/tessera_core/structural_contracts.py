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
