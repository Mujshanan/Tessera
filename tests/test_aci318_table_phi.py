import pytest
from pydantic import ValidationError

from tessera_core.aci318_table_phi import (
    ACI318TablePhiInput,
    evaluate_aci318_25_table_phi_candidate,
)


def _input(**overrides):
    values = {
        "net_tensile_strain": 0.002,
        "yield_strain_limit": 0.002,
        "transverse_reinforcement": "OTHER",
        "use_compression_controlled_phi_in_transition": False,
    }
    values.update(overrides)
    return ACI318TablePhiInput(**values)


@pytest.mark.parametrize(("kind", "phi_cc"), [("OTHER", 0.65), ("SPIRAL_25_7_3", 0.75)])
def test_compression_controlled_endpoint(kind, phi_cc):
    result = evaluate_aci318_25_table_phi_candidate(
        _input(transverse_reinforcement=kind)
    )
    assert result.classification == "COMPRESSION_CONTROLLED"
    assert result.phi_applied == pytest.approx(phi_cc)


@pytest.mark.parametrize(
    ("kind", "phi_cc", "expected_mid"),
    [("OTHER", 0.65, 0.775), ("SPIRAL_25_7_3", 0.75, 0.825)],
)
def test_transition_is_linear_and_continuous(kind, phi_cc, expected_mid):
    eps_ty = 0.0021
    at_lower = evaluate_aci318_25_table_phi_candidate(
        _input(net_tensile_strain=eps_ty, yield_strain_limit=eps_ty,
               transverse_reinforcement=kind)
    )
    midpoint = evaluate_aci318_25_table_phi_candidate(
        _input(net_tensile_strain=eps_ty + 0.0015, yield_strain_limit=eps_ty,
               transverse_reinforcement=kind)
    )
    at_upper = evaluate_aci318_25_table_phi_candidate(
        _input(net_tensile_strain=eps_ty + 0.003, yield_strain_limit=eps_ty,
               transverse_reinforcement=kind)
    )
    assert at_lower.phi_applied == pytest.approx(phi_cc)
    assert midpoint.classification == "TRANSITION"
    assert midpoint.phi_applied == pytest.approx(expected_mid)
    assert at_upper.classification == "TENSION_CONTROLLED"
    assert at_upper.phi_applied == pytest.approx(0.90)


def test_transition_may_explicitly_use_compression_controlled_phi():
    result = evaluate_aci318_25_table_phi_candidate(
        _input(net_tensile_strain=0.0035,
               use_compression_controlled_phi_in_transition=True)
    )
    assert result.classification == "TRANSITION"
    assert result.transition_lower_phi_permitted
    assert result.phi_transition_candidate > result.phi_applied
    assert result.phi_applied == pytest.approx(0.65)


def test_negative_or_low_net_tensile_strain_is_compression_controlled():
    result = evaluate_aci318_25_table_phi_candidate(
        _input(net_tensile_strain=-0.001)
    )
    assert result.classification == "COMPRESSION_CONTROLLED"
    assert result.phi_applied == pytest.approx(0.65)


@pytest.mark.parametrize(
    "overrides",
    [
        {"net_tensile_strain": float("nan")},
        {"net_tensile_strain": float("inf")},
        {"yield_strain_limit": 0.0},
        {"transverse_reinforcement": "TIES"},
    ],
)
def test_rejects_nonfinite_or_ambiguous_inputs(overrides):
    with pytest.raises(ValidationError):
        _input(**overrides)
