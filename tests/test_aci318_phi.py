import pytest
from pydantic import ValidationError

from tessera_core.aci318_phi import (
    ACI318PhiCapInput,
    evaluate_aci318_25_phi_cap_candidate,
)


def _input(**overrides):
    values = {
        "phi_from_table": 0.90,
        "phi_compression_controlled": 0.65,
        "nominal_axial_strength_kN": 500.0,
        "balanced_nominal_axial_strength_kN": 1000.0,
        "one_tenth_fc_ag_kN": 200.0,
        "nonprestressed_member": True,
        "axial_compression": True,
    }
    values.update(overrides)
    return ACI318PhiCapInput(**values)


def test_phi_cap_interpolates_to_090_at_lower_axial_threshold():
    result = evaluate_aci318_25_phi_cap_candidate(
        _input(nominal_axial_strength_kN=200.0)
    )
    assert result.phi_axial_cap == pytest.approx(0.90)
    assert result.phi_applied == pytest.approx(0.90)
    assert result.applicability == "APPLIED_CANDIDATE"
    assert not result.cap_applied


def test_phi_cap_interpolates_to_phi_cc_at_balanced_point():
    result = evaluate_aci318_25_phi_cap_candidate(
        _input(nominal_axial_strength_kN=1000.0)
    )
    assert result.phi_axial_cap == pytest.approx(0.65)
    assert result.phi_applied == pytest.approx(0.65)


def test_phi_cap_is_linear_at_midpoint_and_never_increases_table_phi():
    result = evaluate_aci318_25_phi_cap_candidate(
        _input(nominal_axial_strength_kN=600.0)
    )
    assert result.phi_axial_cap == pytest.approx(0.775)
    assert result.phi_applied == pytest.approx(0.775)
    assert result.cap_applied

    lower_table_phi = evaluate_aci318_25_phi_cap_candidate(
        _input(phi_from_table=0.70, nominal_axial_strength_kN=600.0)
    )
    assert lower_table_phi.phi_applied == pytest.approx(0.70)
    assert not lower_table_phi.cap_applied


@pytest.mark.parametrize(
    ("pn", "expected"),
    [
        (199.999, "OUTSIDE_AXIAL_INTERVAL"),
        (1000.001, "OUTSIDE_AXIAL_INTERVAL"),
    ],
)
def test_phi_cap_does_not_apply_outside_axial_interval(pn, expected):
    result = evaluate_aci318_25_phi_cap_candidate(
        _input(nominal_axial_strength_kN=pn)
    )
    assert result.applicability == expected
    assert result.phi_axial_cap is None
    assert result.phi_applied == pytest.approx(0.90)


def test_phi_cap_does_not_apply_when_balanced_strength_is_below_threshold():
    result = evaluate_aci318_25_phi_cap_candidate(
        _input(
            nominal_axial_strength_kN=150.0,
            balanced_nominal_axial_strength_kN=150.0,
            one_tenth_fc_ag_kN=200.0,
        )
    )
    assert result.applicability == "BALANCED_STRENGTH_NOT_ABOVE_THRESHOLD"
    assert result.phi_axial_cap is None


def test_phi_cap_is_not_applied_outside_member_scope():
    prestressed = evaluate_aci318_25_phi_cap_candidate(
        _input(nonprestressed_member=False)
    )
    assert prestressed.applicability == "NOT_NONPRESTRESSED"
    assert prestressed.phi_axial_cap is None

    no_compression = evaluate_aci318_25_phi_cap_candidate(
        _input(axial_compression=False)
    )
    assert no_compression.applicability == "NOT_AXIAL_COMPRESSION"
    assert no_compression.phi_axial_cap is None


def test_phi_cap_rejects_nonfinite_or_invalid_strength_inputs():
    with pytest.raises(ValidationError):
        _input(nominal_axial_strength_kN=float("nan"))
    with pytest.raises(ValidationError):
        _input(phi_compression_controlled=1.1)
