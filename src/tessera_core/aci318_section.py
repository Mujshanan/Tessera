"""Parameterized ACI-style rectangular-block section resultants.

This module deliberately requires all stress-block/material parameters from an
externally reviewed source. It does not encode ACI CODE-318-25 numerical
coefficients, strength-reduction factors, or code acceptance rules.

Compression is positive. The compression block is represented by a plane
normal and a neutral-axis depth c measured inward from the most-compressed
section boundary. This produces nominal Pn, Mnx and Mny only.
"""
from __future__ import annotations

from math import cos, isfinite, pi, sin
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tessera_core.rc_column import RCColumnDesignInput


class ACI318SectionParameters(BaseModel):
    """Explicitly supplied parameters; no ACI coefficients are defaulted."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    alpha1: float = Field(gt=0, le=1, allow_inf_nan=False)
    beta1: float = Field(gt=0, le=1, allow_inf_nan=False)
    epsilon_cu: float = Field(gt=0, allow_inf_nan=False)
    steel_modulus_mpa: float = Field(gt=0, allow_inf_nan=False)
    parameter_source: str = Field(min_length=1)
    review_status: Literal["UNREVIEWED", "ENGINEER_REVIEWED"]
    source_document_id: str | None = None
    source_edition: str | None = None
    source_clause_ids: tuple[str, ...] = ()
    source_page_refs: tuple[str, ...] = ()
    source_sha256: str | None = None
    reviewed_by: str | None = None
    reviewed_on: str | None = None

    @model_validator(mode="after")
    def validate_source(self):
        if not self.parameter_source.strip():
            raise ValueError("ACI_PARAMETER_SOURCE_REQUIRED")
        if self.review_status == "ENGINEER_REVIEWED":
            required = {
                "source_document_id": self.source_document_id,
                "source_edition": self.source_edition,
                "source_sha256": self.source_sha256,
                "reviewed_by": self.reviewed_by,
                "reviewed_on": self.reviewed_on,
            }
            missing = [name for name, value in required.items()
                       if not isinstance(value, str) or not value.strip()]
            if not self.source_clause_ids:
                missing.append("source_clause_ids")
            if not self.source_page_refs:
                missing.append("source_page_refs")
            if missing:
                raise ValueError(
                    "ACI_ENGINEER_REVIEW_REQUIRES_TRACEABLE_SOURCE_METADATA:"
                    + ",".join(sorted(missing))
                )
            digest = self.source_sha256
            if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
                raise ValueError("ACI_SOURCE_SHA256_MUST_BE_LOWERCASE_HEX")
        return self


class ACI318NominalSectionResult(BaseModel):
    """Nominal section resultants; not factored design strengths."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    pn_kN: float
    mnx_kNm: float
    mny_kNm: float
    concrete_pn_kN: float
    steel_pn_kN: float
    compression_block_area_mm2: float
    compression_block_centroid_x_mm: float
    compression_block_centroid_y_mm: float
    maximum_steel_strain: float
    minimum_steel_strain: float
    maximum_tensile_steel_strain: float
    neutral_axis_depth_mm: float
    compression_angle_rad: float
    parameter_source: str
    parameter_review_status: str
    status: Literal["NOMINAL_ONLY_NOT_CODE_APPROVED"] = "NOMINAL_ONLY_NOT_CODE_APPROVED"


def _clip_polygon(
    polygon: list[tuple[float, float]],
    nx: float,
    ny: float,
    threshold: float,
) -> list[tuple[float, float]]:
    """Clip polygon to nx*x + ny*y >= threshold."""
    if not polygon:
        return []
    result: list[tuple[float, float]] = []
    previous = polygon[-1]
    previous_value = nx * previous[0] + ny * previous[1] - threshold
    previous_inside = previous_value >= -1e-10
    for current in polygon:
        current_value = nx * current[0] + ny * current[1] - threshold
        current_inside = current_value >= -1e-10
        if current_inside != previous_inside:
            denominator = previous_value - current_value
            if abs(denominator) > 1e-18:
                ratio = previous_value / denominator
                result.append((
                    previous[0] + ratio * (current[0] - previous[0]),
                    previous[1] + ratio * (current[1] - previous[1]),
                ))
        if current_inside:
            result.append(current)
        previous = current
        previous_value = current_value
        previous_inside = current_inside
    return result


def _polygon_area_centroid(
    polygon: list[tuple[float, float]],
) -> tuple[float, float, float]:
    if len(polygon) < 3:
        return 0.0, 0.0, 0.0
    twice_area = cx_sum = cy_sum = 0.0
    for index, (x0, y0) in enumerate(polygon):
        x1, y1 = polygon[(index + 1) % len(polygon)]
        cross = x0 * y1 - x1 * y0
        twice_area += cross
        cx_sum += (x0 + x1) * cross
        cy_sum += (y0 + y1) * cross
    if abs(twice_area) < 1e-16:
        return 0.0, 0.0, 0.0
    signed_area = twice_area / 2.0
    area = abs(signed_area)
    cx = cx_sum / (3.0 * twice_area)
    cy = cy_sum / (3.0 * twice_area)
    return area, cx, cy


def evaluate_aci318_nominal_section(
    design: RCColumnDesignInput,
    *,
    parameters: ACI318SectionParameters,
    neutral_axis_depth_mm: float,
    compression_angle_rad: float,
) -> ACI318NominalSectionResult:
    """Calculate nominal P-Mx-My resultants for one neutral-axis state.

    The angle defines the unit normal pointing toward the most-compressed
    section edge: n=(cos(angle), sin(angle)). The equivalent block depth is
    a=beta1*c. Steel stress is elastic-perfectly-plastic, capped at +/-fy.
    Concrete displaced by bars whose centres lie in the block is subtracted.

    This is a parameterized section calculation, not a full ACI column design:
    no phi factor, axial cap, slenderness, second-order analysis, shear,
    reinforcement detailing, or seismic checks are applied.
    """
    if not isfinite(neutral_axis_depth_mm) or neutral_axis_depth_mm <= 0:
        raise ValueError("NEUTRAL_AXIS_DEPTH_MUST_BE_POSITIVE_FINITE")
    if not isfinite(compression_angle_rad):
        raise ValueError("COMPRESSION_ANGLE_MUST_BE_FINITE")

    nx = cos(compression_angle_rad)
    ny = sin(compression_angle_rad)
    norm = (nx * nx + ny * ny) ** 0.5
    nx /= norm
    ny /= norm

    polygon = [
        (-design.width_mm / 2, -design.depth_mm / 2),
        ( design.width_mm / 2, -design.depth_mm / 2),
        ( design.width_mm / 2,  design.depth_mm / 2),
        (-design.width_mm / 2,  design.depth_mm / 2),
    ]
    support = max(nx * x + ny * y for x, y in polygon)
    block_depth = parameters.beta1 * neutral_axis_depth_mm
    threshold = support - block_depth
    block = _clip_polygon(polygon, nx, ny, threshold)
    area, cx, cy = _polygon_area_centroid(block)

    concrete_stress = parameters.alpha1 * design.concrete_specified_compressive_strength_mpa
    concrete_force_n = concrete_stress * area
    concrete_mx_nmm = concrete_force_n * cy
    concrete_my_nmm = -concrete_force_n * cx

    bar_area = pi * design.longitudinal_bar_diameter_mm**2 / 4.0
    steel_force_n = steel_mx_nmm = steel_my_nmm = 0.0
    strains: list[float] = []
    for bar in design.longitudinal_bar_coordinates:
        projection = nx * bar.x_mm + ny * bar.y_mm
        distance_from_compression_edge = support - projection
        strain = parameters.epsilon_cu * (
            1.0 - distance_from_compression_edge / neutral_axis_depth_mm
        )
        strains.append(strain)
        steel_stress = max(
            -design.reinforcement_specified_yield_strength_mpa,
            min(
                design.reinforcement_specified_yield_strength_mpa,
                parameters.steel_modulus_mpa * strain,
            ),
        )
        force = steel_stress * bar_area
        steel_force_n += force
        steel_mx_nmm += force * bar.y_mm
        steel_my_nmm -= force * bar.x_mm

        if projection >= threshold - 1e-10:
            displaced_concrete = concrete_stress * bar_area
            concrete_force_n -= displaced_concrete
            concrete_mx_nmm -= displaced_concrete * bar.y_mm
            concrete_my_nmm += displaced_concrete * bar.x_mm

    return ACI318NominalSectionResult(
        pn_kN=(concrete_force_n + steel_force_n) / 1000.0,
        mnx_kNm=(concrete_mx_nmm + steel_mx_nmm) / 1_000_000.0,
        mny_kNm=(concrete_my_nmm + steel_my_nmm) / 1_000_000.0,
        concrete_pn_kN=concrete_force_n / 1000.0,
        steel_pn_kN=steel_force_n / 1000.0,
        compression_block_area_mm2=area,
        compression_block_centroid_x_mm=cx,
        compression_block_centroid_y_mm=cy,
        maximum_steel_strain=max(strains),
        minimum_steel_strain=min(strains),
        maximum_tensile_steel_strain=max(0.0, -min(strains)),
        neutral_axis_depth_mm=neutral_axis_depth_mm,
        compression_angle_rad=compression_angle_rad,
        parameter_source=parameters.parameter_source,
        parameter_review_status=parameters.review_status,
    )
