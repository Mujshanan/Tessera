"""Generic strain-compatibility section response; not an ACI 318 design check.

Compression stress/strain are positive. The caller supplies the complete
piecewise-linear constitutive curves; no code factors or material laws are
silently selected here.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from tessera_core.rc_column import RCColumnDesignInput


@dataclass(frozen=True)
class PiecewiseLinearCurve:
    """Ordered (strain, stress_MPa) points with no extrapolation."""

    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError("MATERIAL_CURVE_REQUIRES_TWO_POINTS")
        previous = -math.inf
        for strain, stress in self.points:
            if not math.isfinite(strain) or not math.isfinite(stress):
                raise ValueError("MATERIAL_CURVE_NONFINITE")
            if strain <= previous:
                raise ValueError("MATERIAL_CURVE_STRAIN_MUST_INCREASE")
            previous = strain

    def stress(self, strain: float) -> float:
        if not math.isfinite(strain):
            raise ValueError("SECTION_STRAIN_NONFINITE")
        if strain < self.points[0][0] or strain > self.points[-1][0]:
            raise ValueError("SECTION_STRAIN_OUTSIDE_MATERIAL_CURVE")
        for (e0, s0), (e1, s1) in zip(self.points, self.points[1:]):
            if strain <= e1:
                ratio = (strain - e0) / (e1 - e0)
                return s0 + ratio * (s1 - s0)
        return self.points[-1][1]


@dataclass(frozen=True)
class SectionResponse:
    axial_kN: float
    mx_kNm: float
    my_kNm: float
    concrete_axial_kN: float
    steel_axial_kN: float
    concrete_mesh_fibres: int


def evaluate_section_response(
    design: RCColumnDesignInput,
    *,
    concrete_curve: PiecewiseLinearCurve,
    steel_curve: PiecewiseLinearCurve,
    axial_strain: float,
    curvature_x_per_mm: float,
    curvature_y_per_mm: float,
    fibres_x: int = 80,
    fibres_y: int = 80,
) -> SectionResponse:
    """Integrate section resultants for a declared plane-strain state.

    Strain field: eps(x,y) = axial_strain + kx*y - ky*x.
    Mx = integral(sigma*y dA), My = integral(-sigma*x dA).
    The concrete is integrated over the gross rectangle, then displaced
    concrete at each longitudinal bar is subtracted. Bars are point fibres.
    """

    values = (axial_strain, curvature_x_per_mm, curvature_y_per_mm)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("SECTION_STRAIN_STATE_NONFINITE")
    if fibres_x < 2 or fibres_y < 2:
        raise ValueError("SECTION_FIBRE_GRID_TOO_COARSE")

    dx = design.width_mm / fibres_x
    dy = design.depth_mm / fibres_y
    fibre_area = dx * dy
    concrete_n = concrete_mx = concrete_my = 0.0

    for ix in range(fibres_x):
        x = -design.width_mm / 2 + (ix + 0.5) * dx
        for iy in range(fibres_y):
            y = -design.depth_mm / 2 + (iy + 0.5) * dy
            strain = axial_strain + curvature_x_per_mm * y - curvature_y_per_mm * x
            force = concrete_curve.stress(strain) * fibre_area
            concrete_n += force
            concrete_mx += force * y
            concrete_my -= force * x

    bar_area = math.pi * design.longitudinal_bar_diameter_mm**2 / 4
    steel_n = steel_mx = steel_my = 0.0
    for bar in design.longitudinal_bar_coordinates:
        strain = axial_strain + curvature_x_per_mm * bar.y_mm - curvature_y_per_mm * bar.x_mm
        steel_stress = steel_curve.stress(strain)
        concrete_stress = concrete_curve.stress(strain)
        steel_force = steel_stress * bar_area
        displaced_concrete = concrete_stress * bar_area
        steel_n += steel_force
        steel_mx += steel_force * bar.y_mm
        steel_my -= steel_force * bar.x_mm
        # Correct gross concrete integration for concrete displaced by bars.
        concrete_n -= displaced_concrete
        concrete_mx -= displaced_concrete * bar.y_mm
        concrete_my += displaced_concrete * bar.x_mm

    n_total = concrete_n + steel_n
    mx_total = concrete_mx + steel_mx
    my_total = concrete_my + steel_my
    return SectionResponse(
        axial_kN=n_total / 1000,
        mx_kNm=mx_total / 1_000_000,
        my_kNm=my_total / 1_000_000,
        concrete_axial_kN=concrete_n / 1000,
        steel_axial_kN=steel_n / 1000,
        concrete_mesh_fibres=fibres_x * fibres_y,
    )
