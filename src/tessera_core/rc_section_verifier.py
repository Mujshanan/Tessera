"""Independent numerical cross-check for generic RC section response.

This module deliberately does not import the production section-response
implementation or its material-curve class. It independently evaluates the
declared piecewise-linear curves and midpoint-fibre integration.
"""
from __future__ import annotations

import math
from typing import Sequence

from tessera_core.rc_column import RCColumnDesignInput


def _curve_value(points: Sequence[tuple[float, float]], strain: float) -> float:
    if not math.isfinite(strain):
        raise ValueError("VERIFY_NONFINITE_STRAIN")
    if len(points) < 2:
        raise ValueError("VERIFY_CURVE_TOO_SHORT")
    if strain < points[0][0] or strain > points[-1][0]:
        raise ValueError("VERIFY_STRAIN_OUTSIDE_CURVE")
    for index in range(1, len(points)):
        left_strain, left_stress = points[index - 1]
        right_strain, right_stress = points[index]
        if strain <= right_strain:
            fraction = (strain - left_strain) / (right_strain - left_strain)
            return left_stress + fraction * (right_stress - left_stress)
    return points[-1][1]


def independently_evaluate_section(
    design: RCColumnDesignInput,
    *,
    concrete_points: Sequence[tuple[float, float]],
    steel_points: Sequence[tuple[float, float]],
    axial_strain: float,
    curvature_x_per_mm: float,
    curvature_y_per_mm: float,
    fibres_x: int = 80,
    fibres_y: int = 80,
) -> dict[str, float | int]:
    """Return independently calculated axial force and biaxial moments."""

    if fibres_x < 2 or fibres_y < 2:
        raise ValueError("VERIFY_GRID_TOO_COARSE")
    if not all(math.isfinite(v) for v in
               (axial_strain, curvature_x_per_mm, curvature_y_per_mm)):
        raise ValueError("VERIFY_NONFINITE_STRAIN_STATE")

    cell_x = design.width_mm / fibres_x
    cell_y = design.depth_mm / fibres_y
    d_area = cell_x * cell_y
    c_n = c_mx = c_my = 0.0

    # Independent traversal: y-major rows, then x locations.
    y_locations = (
        -design.depth_mm / 2 + (j + 0.5) * cell_y
        for j in range(fibres_y)
    )
    for y in y_locations:
        x_locations = (
            -design.width_mm / 2 + (i + 0.5) * cell_x
            for i in range(fibres_x)
        )
        for x in x_locations:
            eps = axial_strain + curvature_x_per_mm * y - curvature_y_per_mm * x
            d_force = _curve_value(concrete_points, eps) * d_area
            c_n += d_force
            c_mx += y * d_force
            c_my -= x * d_force

    bar_area = math.pi * (design.longitudinal_bar_diameter_mm / 2) ** 2
    s_n = s_mx = s_my = 0.0
    for reinforcement in design.longitudinal_bar_coordinates:
        eps_bar = (
            axial_strain
            + curvature_x_per_mm * reinforcement.y_mm
            - curvature_y_per_mm * reinforcement.x_mm
        )
        sigma_s = _curve_value(steel_points, eps_bar)
        sigma_c = _curve_value(concrete_points, eps_bar)
        force_s = sigma_s * bar_area
        force_c_removed = sigma_c * bar_area
        s_n += force_s
        s_mx += reinforcement.y_mm * force_s
        s_my -= reinforcement.x_mm * force_s
        c_n -= force_c_removed
        c_mx -= reinforcement.y_mm * force_c_removed
        c_my += reinforcement.x_mm * force_c_removed

    return {
        "axial_kN": (c_n + s_n) / 1000.0,
        "mx_kNm": (c_mx + s_mx) / 1_000_000.0,
        "my_kNm": (c_my + s_my) / 1_000_000.0,
        "concrete_axial_kN": c_n / 1000.0,
        "steel_axial_kN": s_n / 1000.0,
        "concrete_mesh_fibres": fibres_x * fibres_y,
    }


def compare_section_responses(
    production: object,
    independent: dict[str, float | int],
    *,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-9,
) -> dict[str, float | bool]:
    """Compare named resultants and fail closed on disagreement."""

    fields = (
        "axial_kN", "mx_kNm", "my_kNm",
        "concrete_axial_kN", "steel_axial_kN",
    )
    errors: dict[str, float | bool] = {}
    passed = True
    for field in fields:
        actual = float(getattr(production, field))
        expected = float(independent[field])
        error = abs(actual - expected)
        limit = absolute_tolerance + relative_tolerance * max(
            abs(actual), abs(expected)
        )
        errors[field + "_absolute_error"] = error
        if error > limit:
            passed = False
    errors["passed"] = passed
    return errors


# Four-point Gauss-Legendre rule on [-1, 1].
_GAUSS4_NODES = (
    -0.8611363115940526,
    -0.3399810435848563,
     0.3399810435848563,
     0.8611363115940526,
)
_GAUSS4_WEIGHTS = (
    0.3478548451374538,
    0.6521451548625461,
    0.6521451548625461,
    0.3478548451374538,
)


def gauss_legendre_section_reference(
    design: RCColumnDesignInput,
    *,
    concrete_points: Sequence[tuple[float, float]],
    steel_points: Sequence[tuple[float, float]],
    axial_strain: float,
    curvature_x_per_mm: float,
    curvature_y_per_mm: float,
) -> dict[str, float | int]:
    """Independent 4x4 Gauss-Legendre integration of gross concrete section.

    This reference is high-order quadrature, not an exact reference when the
    strain field crosses a kink in a piecewise-linear material curve.
    """
    if not all(math.isfinite(v) for v in
               (axial_strain, curvature_x_per_mm, curvature_y_per_mm)):
        raise ValueError("GAUSS_NONFINITE_STRAIN_STATE")

    half_x = design.width_mm / 2.0
    half_y = design.depth_mm / 2.0
    c_n = c_mx = c_my = 0.0
    for i, xi in enumerate(_GAUSS4_NODES):
        x = half_x * xi
        for j, eta in enumerate(_GAUSS4_NODES):
            y = half_y * eta
            eps = axial_strain + curvature_x_per_mm * y - curvature_y_per_mm * x
            stress = _curve_value(concrete_points, eps)
            d_force = stress * half_x * half_y * _GAUSS4_WEIGHTS[i] * _GAUSS4_WEIGHTS[j]
            c_n += d_force
            c_mx += y * d_force
            c_my -= x * d_force

    bar_area = math.pi * (design.longitudinal_bar_diameter_mm / 2.0) ** 2
    s_n = s_mx = s_my = 0.0
    for reinforcement in design.longitudinal_bar_coordinates:
        eps = (axial_strain
               + curvature_x_per_mm * reinforcement.y_mm
               - curvature_y_per_mm * reinforcement.x_mm)
        steel_force = _curve_value(steel_points, eps) * bar_area
        concrete_force = _curve_value(concrete_points, eps) * bar_area
        s_n += steel_force
        s_mx += reinforcement.y_mm * steel_force
        s_my -= reinforcement.x_mm * steel_force
        c_n -= concrete_force
        c_mx -= reinforcement.y_mm * concrete_force
        c_my += reinforcement.x_mm * concrete_force

    return {
        "axial_kN": (c_n + s_n) / 1000.0,
        "mx_kNm": (c_mx + s_mx) / 1_000_000.0,
        "my_kNm": (c_my + s_my) / 1_000_000.0,
        "concrete_axial_kN": c_n / 1000.0,
        "steel_axial_kN": s_n / 1000.0,
        "concrete_mesh_fibres": 0,
    }
