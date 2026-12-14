from __future__ import annotations

import math
import pytest

from tessera_core.production import build_truss_model, calculate_steel_quantities, make_truss_snapshot
from tessera_core.structural_contracts import (
    CONTRACT_SCHEMA, NODE_CONTRACTS, TRUSS_LOAD_FIELDS, TRUSS_STRUCTURE_FIELDS,
    convert_to_canonical, validate_fields, validate_truss_inputs,
)


def test_all_nine_nodes_have_versioned_input_and_output_contracts():
    assert len(NODE_CONTRACTS) == 9
    for node_id, contract in NODE_CONTRACTS.items():
        assert contract.node_type == node_id
        assert contract.version == "1"
        assert contract.implementation_ref.endswith("/1")
        assert contract.inputs
        assert contract.outputs
    assert CONTRACT_SCHEMA == "TESSERA-NODE-CONTRACTS-0.1"


def test_truss_boundary_contract_declares_canonical_si_units():
    assert {key: field.unit for key, field in TRUSS_STRUCTURE_FIELDS.items()} == {
        "span_m": "m", "rise_m": "m", "area_m2": "m^2",
        "elastic_modulus_pa": "Pa", "steel_density_kg_m3": "kg/m^3",
    }
    assert TRUSS_LOAD_FIELDS["load_N"].unit == "N"


@pytest.mark.parametrize(
    ("value", "domain", "unit", "expected"),
    [(4000.0, "length", "mm", 4.0),
     (1000.0, "area", "mm^2", 0.001),
     (200.0, "stress", "GPa", 200e9),
     (100.0, "force", "kN", 100_000.0)],
)
def test_unit_conversion_golden_vectors(value, domain, unit, expected):
    assert convert_to_canonical(value, domain, unit) == pytest.approx(expected)


def test_m3_truss_model_and_quantity_golden_vector():
    snapshot = make_truss_snapshot()
    objects = snapshot["objects"]
    structure = objects["TRUSS-STRUCTURE"]["payload"]
    load_case = objects["LOAD-CASE-01"]["payload"]
    validate_truss_inputs(structure, load_case)

    model = build_truss_model(structure)
    quantities = calculate_steel_quantities(model, structure["steel_density_kg_m3"])

    assert model["nodes"] == {1: (0.0, 0.0), 2: (4.0, 0.0), 3: (2.0, 3.0)}
    assert [row["role"] for row in model["members"]] == [
        "BOTTOM_CHORD", "LEFT_DIAGONAL", "RIGHT_DIAGONAL"
    ]
    assert quantities["total_gross_volume_m3"] == pytest.approx(0.011211102550927977)
    assert quantities["total_steel_mass_kg"] == pytest.approx(88.00715502478462)


@pytest.mark.parametrize("bad", [True, 0, -1, float("nan"), float("inf"), "4"])
def test_positive_finite_input_contract_rejects_invalid_length(bad):
    structure = make_truss_snapshot()["objects"]["TRUSS-STRUCTURE"]["payload"]
    structure["span_m"] = bad
    with pytest.raises((TypeError, ValueError)):
        validate_fields(structure, TRUSS_STRUCTURE_FIELDS)


def test_load_contract_rejects_wrong_node_and_direction():
    snapshot = make_truss_snapshot()
    structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
    load_case = snapshot["objects"]["LOAD-CASE-01"]["payload"]
    load_case["load_node"] = 2
    with pytest.raises(ValueError, match="apex node 3"):
        validate_truss_inputs(structure, load_case)


def test_contract_rejects_unknown_fields_to_prevent_silent_unit_ambiguity():
    structure = make_truss_snapshot()["objects"]["TRUSS-STRUCTURE"]["payload"]
    structure["span"] = 4000
    with pytest.raises(ValueError, match="unexpected"):
        validate_fields(structure, TRUSS_STRUCTURE_FIELDS)


def test_unit_conversion_rejects_unknown_units_and_non_finite_values():
    with pytest.raises(ValueError, match="unsupported unit"):
        convert_to_canonical(1.0, "length", "ft")
    with pytest.raises(ValueError, match="finite"):
        convert_to_canonical(math.inf, "length", "m")
    with pytest.raises(TypeError):
        convert_to_canonical(True, "length", "m")


def test_evidence_contract_classifier_distinguishes_current_historical_and_unknown():
    from tessera_core.assurance import create_evidence_record
    from tessera_core.structural_contracts import (
        classify_evidence_contract, contract_registry_fingerprint,
    )

    current_fp = contract_registry_fingerprint()
    base = {
        "graph": "a" * 64,
        "node_contracts": current_fp,
        "node_contract_schema": CONTRACT_SCHEMA,
    }
    record = create_evidence_record(
        project_id="P1", revision_id="R1", model_fingerprint="m",
        solver_identity={"solver": "reference"}, verification={"status": "VERIFICATION_PASSED"},
        run_id="RUN1", context_fingerprints=base,
    )
    assert classify_evidence_contract(record)["status"] == "VALID_CURRENT_CONTRACT"

    historical_fp = "b" * 64
    historical_context = {**base, "node_contracts": historical_fp}
    historical = create_evidence_record(
        project_id="P1", revision_id="R0", model_fingerprint="m0",
        solver_identity={"solver": "reference"}, verification={"status": "VERIFICATION_PASSED"},
        run_id="RUN0", context_fingerprints=historical_context,
    )
    assert classify_evidence_contract(historical)["status"] == "UNKNOWN_CONTRACT"
    trusted_archive = {CONTRACT_SCHEMA: {historical_fp}}
    assert classify_evidence_contract(
        historical, known_registry_fingerprints=trusted_archive
    )["status"] == "VALID_HISTORICAL_CONTRACT"

    tampered = dict(record)
    tampered["run_id"] = "TAMPERED"
    assert classify_evidence_contract(tampered)["status"] == "INVALID_EVIDENCE"
    assert classify_evidence_contract(
        record, expected_graph_fingerprint="c" * 64
    )["status"] == "GRAPH_MISMATCH"
