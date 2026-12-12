"""Production RC section response by rectangular midpoint-fibre integration.

This is a mechanics kernel, not an ACI 318 design check. Material curves and
strain state are explicit inputs. Compression-positive stress is assumed;
the caller owns the constitutive model and design-code obligations.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from tessera_core.rc_column import RCColumnDesignInput


@dataclass(frozen=True, slots=True)
class SectionResponse:
    axial_kN: float
    mx_kNm: float
    my_kNm: float
    concrete_axial_kN: float
    steel_axial_kN: float
    concrete_mesh_fibres: int
    axial_strain: float
    curvature_x_per_mm: float
    curvature_y_per_mm: float


def _interpolate_material_curve(
    curve: Sequence[tuple[float, float]], strain: float, label: str
) -> float:
    if not math.isfinite(strain):
        raise ValueError(f"{label}_NONFINITE_STRAIN")
    if len(curve) < 2:
        raise ValueError(f"{label}_CURVE_TOO_SHORT")
    previous = None
    for point in curve:
        if len(point) != 2:
            raise ValueError(f"{label}_CURVE_POINT_INVALID")
        eps, stress = float(point[0]), float(point[1])
        if not math.isfinite(eps) or not math.isfinite(stress):
            raise ValueError(f"{label}_CURVE_NONFINITE")
        if previous is not None and eps <= previous:
            raise ValueError(f"{label}_CURVE_STRAINS_NOT_STRICTLY_INCREASING")
        previous = eps
    if strain < curve[0][0] or strain > curve[-1][0]:
        raise ValueError(f"{label}_STRAIN_OUTSIDE_CURVE")
    for left, right in zip(curve[:-1], curve[1:]):
        e0, s0 = left
        e1, s1 = right
        if strain <= e1:
            ratio = (strain - e0) / (e1 - e0)
            return s0 + ratio * (s1 - s0)
    return float(curve[-1][1])


def evaluate_section_response(
    design: RCColumnDesignInput,
    *,
    concrete_points: Sequence[tuple[float, float]],
    steel_points: Sequence[tuple[float, float]],
    axial_strain: float,
    curvature_x_per_mm: float,
    curvature_y_per_mm: float,
    fibres_x: int = 80,
    fibres_y: int = 80,
) -> SectionResponse:
    """Integrate section resultants for a prescribed plane-strain state.

    Stress is positive in compression. Positive Mx follows +y times force;
    positive My follows -x times force, matching the section verifier's axis
    convention. Steel is added and displaced concrete is subtracted at each
    bar centroid. No strain-state root solve or code strength reduction occurs.
    """
    if isinstance(fibres_x, bool) or isinstance(fibres_y, bool):
        raise ValueError("RC_FIBRE_COUNTS_MUST_BE_INTEGERS")
    if not isinstance(fibres_x, int) or not isinstance(fibres_y, int):
        raise ValueError("RC_FIBRE_COUNTS_MUST_BE_INTEGERS")
    if fibres_x < 2 or fibres_y < 2:
        raise ValueError("RC_FIBRE_GRID_TOO_COARSE")
    state = (axial_strain, curvature_x_per_mm, curvature_y_per_mm)
    if not all(math.isfinite(value) for value in state):
        raise ValueError("RC_STRAIN_STATE_MUST_BE_FINITE")

    dx = design.width_mm / fibres_x
    dy = design.depth_mm / fibres_y
    cell_area = dx * dy
    concrete_n = concrete_mx = concrete_my = 0.0

    for j in range(fibres_y):
        y = -design.depth_mm / 2.0 + (j + 0.5) * dy
        for i in range(fibres_x):
            x = -design.width_mm / 2.0 + (i + 0.5) * dx
            strain = axial_strain + curvature_x_per_mm * y - curvature_y_per_mm * x
            stress = _interpolate_material_curve(concrete_points, strain, "RC_CONCRETE")
            force = stress * cell_area
            concrete_n += force
            concrete_mx += y * force
            concrete_my -= x * force

    bar_area = design.longitudinal_bar_area_mm2
    steel_n = steel_mx = steel_my = 0.0
    for bar in design.longitudinal_bar_coordinates:
        strain = (
            axial_strain
            + curvature_x_per_mm * bar.y_mm
            - curvature_y_per_mm * bar.x_mm
        )
        steel_stress = _interpolate_material_curve(steel_points, strain, "RC_STEEL")
        displaced_concrete_stress = _interpolate_material_curve(
            concrete_points, strain, "RC_CONCRETE"
        )
        steel_force = steel_stress * bar_area
        displaced_concrete_force = displaced_concrete_stress * bar_area
        steel_n += steel_force
        steel_mx += bar.y_mm * steel_force
        steel_my -= bar.x_mm * steel_force
        concrete_n -= displaced_concrete_force
        concrete_mx -= bar.y_mm * displaced_concrete_force
        concrete_my += bar.x_mm * displaced_concrete_force

    values = (concrete_n, concrete_mx, concrete_my, steel_n, steel_mx, steel_my)
    if not all(math.isfinite(value) for value in values):
        raise ArithmeticError("RC_SECTION_RESULT_NONFINITE")
    return SectionResponse(
        axial_kN=(concrete_n + steel_n) / 1000.0,
        mx_kNm=(concrete_mx + steel_mx) / 1_000_000.0,
        my_kNm=(concrete_my + steel_my) / 1_000_000.0,
        concrete_axial_kN=concrete_n / 1000.0,
        steel_axial_kN=steel_n / 1000.0,
        concrete_mesh_fibres=fibres_x * fibres_y,
        axial_strain=axial_strain,
        curvature_x_per_mm=curvature_x_per_mm,
        curvature_y_per_mm=curvature_y_per_mm,
    )
