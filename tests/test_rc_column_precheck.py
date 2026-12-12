from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from tessera_core.rc_column import RCColumnDesignInput
from tessera_core.rc_column_precheck import (
    PRECHECK_REQUIRED_IDS,
    RCColumnPrecheckEvidence,
    evaluate_rc_column_precheck,
)
from tessera_core.rc_column_precheck_verifier import (
    independently_recompute_rc_column_precheck,
)


def _design_payload():
    bars = [
        {"x_mm": -142.0, "y_mm": -142.0},
        {"x_mm": 0.0, "y_mm": -142.0},
        {"x_mm": 142.0, "y_mm": -142.0},
        {"x_mm": 142.0, "y_mm": 142.0},
        {"x_mm": 0.0, "y_mm": 142.0},
        {"x_mm": -142.0, "y_mm": 142.0},
        {"x_mm": -142.0, "y_mm": 0.0},
        {"x_mm": 142.0, "y_mm": 0.0},
    ]
    return {
        "schema_id": "TESSERA-RC-COLUMN-INPUT-0.2",
        "project_id": "CC001-SYNTHETIC",
        "revision_id": "R0",
        "design_code": "ACI318-25",
        "design_code_edition": "ACI CODE-318-25 SI",
        "jurisdiction_and_amendments": "UNCONFIRMED-RD-FIXTURE",
        "width_mm": 400.0,
        "depth_mm": 400.0,
        "unsupported_height_mm": 3300.0,
        "effective_height_mm": 2475.0,
        "effective_height_basis": "Synthetic fixed-fixed braced assumption; source review required",
        "frame_classification": "BRACED",
        "top_restraint": "FIXED",
        "bottom_restraint": "FIXED",
        "concrete_specified_compressive_strength_mpa": 30.0,
        "reinforcement_specified_yield_strength_mpa": 460.0,
        "longitudinal_bar_diameter_mm": 20.0,
        "longitudinal_bar_coordinates": bars,
        "nominal_cover_to_link_outer_face_mm": 40.0,
        "link_diameter_mm": 8.0,
        "link_spacing_mm": 200.0,
        "link_arrangement": "Synthetic perimeter link; crossties not confirmed",
        "all_longitudinal_bars_laterally_restrained": True,
        "load_combination_id": "SYNTHETIC-ULS-01",
        "actions_are_factored_uls": True,
        "axial_compression_uls_kN": 1200.0,
        "mx_uls_kNm": 90.0,
        "my_uls_kNm": 45.0,
        "vx_uls_kN": 45.0,
        "vy_uls_kN": 25.0,
        "mx_end_1_uls_kNm": 90.0,
        "mx_end_2_uls_kNm": 90.0,
        "my_end_1_uls_kNm": 45.0,
        "my_end_2_uls_kNm": 45.0,
        "assumptions_and_sources": ("Synthetic R&D fixture only",),
    }


def _complete_evidence():
    return {
        "code_basis_record_id": "SRC-CODE-BASIS",
        "load_combination_record_id": "SRC-ULS-COMBINATION",
        "restraint_model_record_id": "SRC-RESTRAINT-MODEL",
        "effective_height_record_id": "SRC-EFFECTIVE-HEIGHT",
        "reinforcement_layout_record_id": "SRC-BAR-LAYOUT",
        "cover_basis_record_id": "SRC-COVER",
        "concrete_material_record_id": "SRC-CONCRETE",
        "reinforcement_material_record_id": "SRC-STEEL",
    }


def test_complete_input_and_references_pass_readiness_only():
    design = RCColumnDesignInput.model_validate(_design_payload())
    result = evaluate_rc_column_precheck(design, _complete_evidence())
    assert result.summary.verdict == "PASS"
    assert result.readiness == "READY_FOR_ENGINEERING_CHECKS"
    assert result.scope == "INPUT_READINESS_ONLY_NOT_CODE_COMPLIANCE"
    assert len(result.clause_results) == len(PRECHECK_REQUIRED_IDS)
    assert result.metrics["bar_count"] == 8
    assert result.metrics["longitudinal_steel_area_mm2"] == pytest.approx(
        8 * math.pi * 20.0**2 / 4.0
    )


def test_missing_provenance_reference_abstains_not_fails():
    evidence = _complete_evidence()
    evidence["effective_height_record_id"] = None
    result = evaluate_rc_column_precheck(_design_payload(), evidence)
    assert result.summary.verdict == "ABSTAIN"
    assert result.readiness == "BLOCKED"
    row = next(r for r in result.clause_results
               if r.clause_id == "CC001.PRECHECK.EFFECTIVE_HEIGHT_REFERENCE")
    assert row.status == "ABSTAIN"
    assert row.reason_code == "PRECHECK_EFFECTIVE_HEIGHT_REFERENCE_MISSING"


def test_malformed_design_is_rejected_at_input_boundary():
    payload = _design_payload()
    payload.pop("my_uls_kNm")
    with pytest.raises(ValidationError):
        evaluate_rc_column_precheck(payload, _complete_evidence())


def test_outside_cover_envelope_is_rejected_by_input_contract():
    payload = _design_payload()
    payload["longitudinal_bar_coordinates"][0]["x_mm"] = 190.0
    with pytest.raises(ValidationError):
        RCColumnDesignInput.model_validate(payload)


def test_independent_reference_recomputes_precheck_metrics():
    design = RCColumnDesignInput.model_validate(_design_payload())
    result = evaluate_rc_column_precheck(design, _complete_evidence())
    reference = independently_recompute_rc_column_precheck(
        design.model_dump(mode="json"), result.model_dump(mode="json")
    )
    assert reference["verified"] is True
    assert reference["mismatched_metrics"] == []


def test_independent_reference_detects_tampered_metric():
    design = RCColumnDesignInput.model_validate(_design_payload())
    result = evaluate_rc_column_precheck(design, _complete_evidence())
    tampered = result.model_dump(mode="json")
    tampered["metrics"]["longitudinal_steel_ratio"] += 0.01
    reference = independently_recompute_rc_column_precheck(
        design.model_dump(mode="json"), tampered
    )
    assert reference["verified"] is False
    assert "longitudinal_steel_ratio" in reference["mismatched_metrics"]


def test_input_contract_rejects_duplicate_bar_coordinates():
    payload = _design_payload()
    payload["longitudinal_bar_coordinates"][1] = dict(payload["longitudinal_bar_coordinates"][0])
    with pytest.raises(ValidationError, match="BAR_COORDINATES_DUPLICATE"):
        RCColumnDesignInput.model_validate(payload)



def test_independent_reference_detects_input_fingerprint_mismatch():
    design = RCColumnDesignInput.model_validate(_design_payload())
    result = evaluate_rc_column_precheck(design, _complete_evidence())
    tampered = result.model_dump(mode="json")
    tampered["input_fingerprint"] = "0" * 64
    reference = independently_recompute_rc_column_precheck(
        design.model_dump(mode="json"), tampered
    )
    assert reference["verified"] is False
    assert "input_fingerprint" in reference["mismatched_metrics"]


def test_nominal_workflow_abstains_when_precheck_references_are_absent():
    from math import pi
    from tessera_adapters.rc_column_workflow import run_rc_column_nominal_workflow
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid
    from test_aci318_section import _parameters

    design = RCColumnDesignInput.model_validate(_design_payload())
    result = run_rc_column_nominal_workflow(
        gate=None,
        project_id="CC001-SYNTHETIC",
        revision_id="R0",
        run_id="PRECHECK-MISSING-REFS",
        design=design,
        parameters=_parameters(),
        grid=ACI318NominalInteractionGrid(
            neutral_axis_depths_mm=(50.0, 200.0),
            compression_angles_rad=(0.0, pi / 4),
        ),
    )
    assert result["workflow_status"] == "ABSTAINED"
    assert result["precheck_status"] == "MISSING_EVIDENCE_REFERENCES"
    assert result["cal"]["cal_verdict"] == "ABSTAIN"
    assert result["calculation_status"] == "NOT_EXECUTED"



def test_independent_reference_rejects_removed_provenance_row():
    design = RCColumnDesignInput.model_validate(_design_payload())
    result = evaluate_rc_column_precheck(design, _complete_evidence())
    tampered = result.model_dump(mode="json")
    for row in tampered["clause_results"]:
        if row["clause_id"] == "CC001.PRECHECK.CODE_BASIS_REFERENCE":
            row["source_record_id"] = None
    reference = independently_recompute_rc_column_precheck(
        design.model_dump(mode="json"), tampered
    )
    assert reference["verified"] is False
    assert any(
        item.startswith("precheck_source_reference:")
        for item in reference["mismatched_metrics"]
    )
