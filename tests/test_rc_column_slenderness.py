import math

import pytest
from pydantic import ValidationError

from test_aci318_section import _design
from tessera_core.rc_column_slenderness import (
    RCColumnEffectiveLengthEvidence,
    evaluate_rc_column_geometric_slenderness,
)


def _evidence(x=2475.0, y=2475.0):
    return RCColumnEffectiveLengthEvidence(
        effective_length_about_x_mm=x,
        effective_length_about_y_mm=y,
        structural_model_record_id="SYNTHETIC-STRUCTURAL-MODEL",
        x_effective_length_basis_record_id="SYNTHETIC-X-EFFECTIVE-LENGTH-BASIS",
        y_effective_length_basis_record_id="SYNTHETIC-Y-EFFECTIVE-LENGTH-BASIS",
    )


def test_geometric_slenderness_uses_correct_rectangular_gross_section_radii():
    design = _design()
    result = evaluate_rc_column_geometric_slenderness(design, _evidence())

    assert result.x_axis.radius_of_gyration_mm == pytest.approx(
        design.depth_mm / math.sqrt(12.0)
    )
    assert result.y_axis.radius_of_gyration_mm == pytest.approx(
        design.width_mm / math.sqrt(12.0)
    )
    assert result.x_axis.effective_length_over_radius == pytest.approx(
        2475.0 / (design.depth_mm / math.sqrt(12.0))
    )
    assert result.y_axis.effective_length_over_radius == pytest.approx(
        2475.0 / (design.width_mm / math.sqrt(12.0))
    )


def test_axis_specific_effective_lengths_are_not_collapsed_to_one_value():
    result = evaluate_rc_column_geometric_slenderness(
        _design(), _evidence(x=2400.0, y=2700.0)
    )
    assert result.x_axis.effective_length_mm == 2400.0
    assert result.y_axis.effective_length_mm == 2700.0
    assert result.x_axis.effective_length_over_radius != (
        result.y_axis.effective_length_over_radius
    )


def test_result_never_claims_aci_classification_or_second_order_disposition():
    result = evaluate_rc_column_geometric_slenderness(_design(), _evidence())
    assert result.classification == "NOT_ASSESSED_CODE_LIMIT_SOURCE_REQUIRED"
    assert result.second_order_requirement == "NOT_ASSESSED"
    assert result.scope == "GEOMETRIC_RATIO_ONLY_NOT_ACI_COMPLIANCE"


@pytest.mark.parametrize(
    "field",
    [
        "structural_model_record_id",
        "x_effective_length_basis_record_id",
        "y_effective_length_basis_record_id",
    ],
)
def test_effective_length_provenance_is_required(field):
    payload = _evidence().model_dump()
    payload[field] = ""
    with pytest.raises(ValidationError):
        RCColumnEffectiveLengthEvidence.model_validate(payload)


@pytest.mark.parametrize("value", [0.0, -1.0, float("nan"), float("inf")])
def test_effective_lengths_must_be_positive_and_finite(value):
    with pytest.raises(ValidationError):
        _evidence(x=value)


def test_square_section_has_equal_gross_section_radii():
    design = _design()
    # _design fixture is square in the current CC-001 benchmark.
    result = evaluate_rc_column_geometric_slenderness(design, _evidence())
    assert result.x_axis.radius_of_gyration_mm == pytest.approx(
        result.y_axis.radius_of_gyration_mm
    )

from tessera_core.rc_column_slenderness_verifier import (
    independently_verify_rc_column_geometric_slenderness,
)


def test_independent_reference_reproduces_axis_metrics():
    design = _design()
    evidence = _evidence(x=2300.0, y=2600.0)
    result = evaluate_rc_column_geometric_slenderness(design, evidence)
    reference = independently_verify_rc_column_geometric_slenderness(
        design.model_dump(mode="json"),
        evidence.model_dump(mode="json"),
        result.model_dump(mode="json"),
    )
    assert reference["verified"] is True
    assert reference["aci_code_compliance"] == "NOT_ASSESSED"


def test_independent_reference_detects_tampered_slenderness_ratio():
    design = _design()
    evidence = _evidence()
    result = evaluate_rc_column_geometric_slenderness(design, evidence).model_dump(mode="json")
    result["x_axis"]["effective_length_over_radius"] += 1.0
    reference = independently_verify_rc_column_geometric_slenderness(
        design.model_dump(mode="json"), evidence.model_dump(mode="json"), result
    )
    assert reference["verified"] is False
    assert "x_axis.effective_length_over_radius" in reference["mismatches"]


def test_independent_reference_rejects_missing_effective_length_provenance():
    design = _design()
    evidence = _evidence().model_dump(mode="json")
    evidence["x_effective_length_basis_record_id"] = ""
    result = evaluate_rc_column_geometric_slenderness(
        design, _evidence()
    ).model_dump(mode="json")
    reference = independently_verify_rc_column_geometric_slenderness(
        design.model_dump(mode="json"), evidence, result
    )
    assert reference["verified"] is False
    assert "missing_provenance:x_effective_length_basis_record_id" in reference["mismatches"]
