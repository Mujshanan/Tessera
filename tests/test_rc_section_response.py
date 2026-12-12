import math

import pytest

from tessera_core.rc_column import LongitudinalBarCoordinate, RCColumnDesignInput
from tessera_core.rc_section import evaluate_section_response
from tessera_core.rc_section_verifier import (
    compare_section_responses,
    gauss_legendre_section_reference,
    independently_evaluate_section,
)


@pytest.fixture
def section():
    return RCColumnDesignInput(
        400.0, 400.0, 20.0,
        (
            LongitudinalBarCoordinate(-150.0, -150.0),
            LongitudinalBarCoordinate(150.0, -150.0),
            LongitudinalBarCoordinate(150.0, 150.0),
            LongitudinalBarCoordinate(-150.0, 150.0),
        ),
    )


# Deliberately simple linear elastic curves for mechanics-kernel tests only;
# these are not ACI design stress blocks or code-approved material models.
CONCRETE = ((-0.01, 0.0), (0.0, 0.0), (0.01, 250.0))
STEEL = ((-0.05, -10000.0), (0.0, 0.0), (0.05, 10000.0))


def test_uniform_compression_is_symmetric(section):
    response = evaluate_section_response(
        section, concrete_points=CONCRETE, steel_points=STEEL,
        axial_strain=0.002, curvature_x_per_mm=0.0,
        curvature_y_per_mm=0.0, fibres_x=80, fibres_y=80,
    )
    assert response.axial_kN > 0
    assert response.mx_kNm == pytest.approx(0.0, abs=1e-10)
    assert response.my_kNm == pytest.approx(0.0, abs=1e-10)
    assert response.concrete_mesh_fibres == 6400


def test_production_midpoint_and_independent_midpoint_agree(section):
    args = dict(
        concrete_points=CONCRETE, steel_points=STEEL,
        axial_strain=0.001, curvature_x_per_mm=1e-6,
        curvature_y_per_mm=-0.5e-6, fibres_x=80, fibres_y=80,
    )
    production = evaluate_section_response(section, **args)
    reference = independently_evaluate_section(section, **args)
    comparison = compare_section_responses(
        production, reference, absolute_tolerance=1e-9,
        relative_tolerance=1e-10,
    )
    assert comparison["passed"] is True


def test_uniform_linear_material_strain_state_matches_quadrature(section):
    # Constant strain produces constant stress, so 4x4 Gauss integration
    # exactly integrates the rectangular concrete block and bar resultants.
    args = dict(
        concrete_points=CONCRETE, steel_points=STEEL,
        axial_strain=0.002, curvature_x_per_mm=0.0,
        curvature_y_per_mm=0.0,
    )
    production = evaluate_section_response(
        section, **args, fibres_x=160, fibres_y=160
    )
    quadrature = gauss_legendre_section_reference(section, **args)
    assert production.axial_kN == pytest.approx(quadrature["axial_kN"], rel=1e-10)
    assert production.mx_kNm == pytest.approx(0.0, abs=1e-10)
    assert production.my_kNm == pytest.approx(0.0, abs=1e-10)


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"fibres_x": 1}, "RC_FIBRE_GRID_TOO_COARSE"),
        ({"fibres_y": True}, "RC_FIBRE_COUNTS_MUST_BE_INTEGERS"),
        ({"axial_strain": float("nan")}, "RC_STRAIN_STATE_MUST_BE_FINITE"),
        ({"concrete_points": ((0.0, 0.0), (0.0, 1.0))},
         "RC_CONCRETE_CURVE_STRAINS_NOT_STRICTLY_INCREASING"),
        ({"steel_points": ((0.0, 0.0), (0.01, float("inf")))},
         "RC_STEEL_CURVE_NONFINITE"),
    ],
)
def test_section_response_fails_closed(section, overrides, error):
    args = dict(
        concrete_points=CONCRETE, steel_points=STEEL,
        axial_strain=0.001, curvature_x_per_mm=0.0,
        curvature_y_per_mm=0.0, fibres_x=20, fibres_y=20,
    )
    args.update(overrides)
    with pytest.raises(ValueError, match=error):
        evaluate_section_response(section, **args)
