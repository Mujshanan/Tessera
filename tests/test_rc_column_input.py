import math

import pytest

from tessera_core.rc_column import (
    LongitudinalBarCoordinate,
    RCColumnDesignInput,
)
from tessera_core.rc_section_verifier import independently_evaluate_section


def valid_column() -> RCColumnDesignInput:
    return RCColumnDesignInput(
        width_mm=400.0,
        depth_mm=400.0,
        longitudinal_bar_diameter_mm=20.0,
        longitudinal_bar_coordinates=(
            LongitudinalBarCoordinate(-150.0, -150.0),
            LongitudinalBarCoordinate(150.0, -150.0),
            LongitudinalBarCoordinate(150.0, 150.0),
            LongitudinalBarCoordinate(-150.0, 150.0),
        ),
    )


def test_rc_column_input_exposes_equal_diameter_steel_area():
    column = valid_column()
    one_bar = math.pi * 10.0**2
    assert column.longitudinal_bar_area_mm2 == pytest.approx(one_bar)
    assert column.total_longitudinal_steel_area_mm2 == pytest.approx(4.0 * one_bar)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"width_mm": 0.0}, "RC_SECTION_DIMENSIONS_MUST_BE_POSITIVE"),
        ({"depth_mm": -1.0}, "RC_SECTION_DIMENSIONS_MUST_BE_POSITIVE"),
        ({"width_mm": float("nan")}, "RC_SECTION_DIMENSIONS_MUST_BE_FINITE"),
        ({"longitudinal_bar_diameter_mm": 0.0}, "RC_BAR_DIAMETER_MUST_BE_POSITIVE"),
        ({"longitudinal_bar_diameter_mm": 400.0}, "RC_BAR_DIAMETER_MUST_BE_SMALLER_THAN_SECTION"),
        ({"longitudinal_bar_coordinates": ()}, "RC_LONGITUDINAL_BARS_MUST_BE_NONEMPTY_TUPLE"),
    ],
)
def test_rc_column_input_rejects_invalid_geometry(kwargs, error):
    values = {
        "width_mm": 400.0,
        "depth_mm": 400.0,
        "longitudinal_bar_diameter_mm": 20.0,
        "longitudinal_bar_coordinates": (
            LongitudinalBarCoordinate(-150.0, -150.0),
            LongitudinalBarCoordinate(150.0, -150.0),
            LongitudinalBarCoordinate(150.0, 150.0),
            LongitudinalBarCoordinate(-150.0, 150.0),
        ),
    }
    values.update(kwargs)
    with pytest.raises(ValueError, match=error):
        RCColumnDesignInput(**values)


def test_rc_column_input_rejects_bar_outside_section():
    with pytest.raises(ValueError, match="RC_BAR_CENTROID_OUTSIDE_SECTION"):
        RCColumnDesignInput(
            400.0, 400.0, 20.0,
            (LongitudinalBarCoordinate(201.0, 0.0),),
        )


def test_rc_column_input_rejects_duplicate_bar_centroids():
    bar = LongitudinalBarCoordinate(150.0, 150.0)
    with pytest.raises(ValueError, match="RC_DUPLICATE_BAR_CENTROID"):
        RCColumnDesignInput(400.0, 400.0, 20.0, (bar, bar))


def test_rc_column_input_rejects_nonfinite_bar_coordinate():
    with pytest.raises(ValueError, match="RC_BAR_COORDINATES_MUST_BE_FINITE"):
        LongitudinalBarCoordinate(float("inf"), 0.0)


def test_existing_independent_section_verifier_imports_with_typed_input():
    column = valid_column()
    result = independently_evaluate_section(
        column,
        concrete_points=((-0.01, 0.0), (0.0, 0.0), (0.003, 25.0)),
        steel_points=((-0.05, -500.0), (0.0, 0.0), (0.05, 500.0)),
        axial_strain=0.001,
        curvature_x_per_mm=0.0,
        curvature_y_per_mm=0.0,
        fibres_x=20,
        fibres_y=20,
    )
    assert math.isfinite(result["axial_kN"])
    assert result["concrete_mesh_fibres"] == 400
