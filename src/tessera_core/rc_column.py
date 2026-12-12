"""Strict, unit-explicit input contract for RC-COLUMN-001.

This module validates the completeness and geometry of the declared input
snapshot. It does not perform BS 8110 design checks or certify a column.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class BarCoordinate(StrictModel):
    """Longitudinal bar centre in mm relative to the section centroid."""

    x_mm: float = Field(allow_inf_nan=False)
    y_mm: float = Field(allow_inf_nan=False)


class RCColumnDesignInput(StrictModel):
    """Complete declared input for one rectangular RC column design run.

    All dimensional field units are encoded in field names. No design
    assumptions are silently supplied by this model.
    """

    schema_id: Literal["TESSERA-RC-COLUMN-INPUT-0.1"]
    project_id: str = Field(min_length=1)
    revision_id: str = Field(min_length=1)
    design_code: Literal["BS8110-1"]
    design_code_edition: str = Field(min_length=1)
    jurisdiction_and_amendments: str = Field(min_length=1)

    width_mm: float = Field(gt=0, allow_inf_nan=False)
    depth_mm: float = Field(gt=0, allow_inf_nan=False)
    unsupported_height_mm: float = Field(gt=0, allow_inf_nan=False)
    effective_height_mm: float = Field(gt=0, allow_inf_nan=False)
    effective_height_basis: str = Field(min_length=1)
    frame_classification: Literal["BRACED", "UNBRACED"]
    top_restraint: Literal["FIXED", "PINNED", "PARTIALLY_RESTRAINED"]
    bottom_restraint: Literal["FIXED", "PINNED", "PARTIALLY_RESTRAINED"]

    concrete_characteristic_cube_strength_mpa: float = Field(gt=0, allow_inf_nan=False)
    reinforcement_characteristic_yield_strength_mpa: float = Field(gt=0, allow_inf_nan=False)
    longitudinal_bar_diameter_mm: float = Field(gt=0, allow_inf_nan=False)
    longitudinal_bar_coordinates: tuple[BarCoordinate, ...] = Field(min_length=4, strict=False)
    nominal_cover_to_link_outer_face_mm: float = Field(ge=0, allow_inf_nan=False)
    link_diameter_mm: float = Field(gt=0, allow_inf_nan=False)
    link_spacing_mm: float = Field(gt=0, allow_inf_nan=False)
    link_arrangement: str = Field(min_length=1)
    all_longitudinal_bars_laterally_restrained: bool

    load_combination_id: str = Field(min_length=1)
    actions_are_factored_uls: bool
    axial_compression_uls_kN: float = Field(gt=0, allow_inf_nan=False)
    mx_uls_kNm: float = Field(allow_inf_nan=False)
    my_uls_kNm: float = Field(allow_inf_nan=False)
    vx_uls_kN: float = Field(allow_inf_nan=False)
    vy_uls_kN: float = Field(allow_inf_nan=False)

    mx_end_1_uls_kNm: float = Field(allow_inf_nan=False)
    mx_end_2_uls_kNm: float = Field(allow_inf_nan=False)
    my_end_1_uls_kNm: float = Field(allow_inf_nan=False)
    my_end_2_uls_kNm: float = Field(allow_inf_nan=False)

    assumptions_and_sources: tuple[str, ...] = Field(min_length=1, strict=False)

    @model_validator(mode="after")
    def validate_reinforcement_geometry(self):
        coordinates = [(bar.x_mm, bar.y_mm) for bar in self.longitudinal_bar_coordinates]
        if len(set(coordinates)) != len(coordinates):
            raise ValueError("BAR_COORDINATES_DUPLICATE")

        # Cover is defined to the outside of the link cage. Bar centres must
        # therefore remain inside the face by cover + link radius + bar radius.
        centre_offset = (
            self.nominal_cover_to_link_outer_face_mm
            + self.link_diameter_mm
            + self.longitudinal_bar_diameter_mm / 2.0
        )
        x_limit = self.width_mm / 2.0 - centre_offset
        y_limit = self.depth_mm / 2.0 - centre_offset
        if x_limit <= 0 or y_limit <= 0:
            raise ValueError("REINFORCEMENT_COVER_GEOMETRY_INFEASIBLE")
        for x_mm, y_mm in coordinates:
            if abs(x_mm) > x_limit or abs(y_mm) > y_limit:
                raise ValueError("BAR_OUTSIDE_COVERED_SECTION")

        if not self.all_longitudinal_bars_laterally_restrained:
            raise ValueError("LATERAL_RESTRAINT_NOT_ESTABLISHED")
        if self.frame_classification == "UNBRACED" and "sway" not in self.effective_height_basis.lower():
            raise ValueError("UNBRACED_EFFECTIVE_HEIGHT_BASIS_MUST_ADDRESS_SWAY")
        if not self.actions_are_factored_uls:
            raise ValueError("ACTIONS_MUST_BE_DECLARED_FACTORED_ULS")
        return self

    def canonical_payload(self) -> dict:
        return self.model_dump(mode="json")

    def fingerprint(self) -> str:
        encoded = json.dumps(
            self.canonical_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        return sha256(encoded).hexdigest()


def reinforcement_geometry_summary(design: RCColumnDesignInput) -> dict[str, float | int]:
    """Return geometric reinforcement quantities; no code resistance is implied.

    Coordinates are measured from the gross concrete-section centroid. The
    returned second moments are discrete bar-area contributions only; they
    are not transformed-section properties and do not subtract displaced
    concrete.
    """
    import math

    bar_area_mm2 = math.pi * design.longitudinal_bar_diameter_mm**2 / 4.0
    bar_count = len(design.longitudinal_bar_coordinates)
    steel_area_mm2 = bar_count * bar_area_mm2
    gross_area_mm2 = design.width_mm * design.depth_mm
    x_bar_centroid_mm = sum(bar.x_mm for bar in design.longitudinal_bar_coordinates) / bar_count
    y_bar_centroid_mm = sum(bar.y_mm for bar in design.longitudinal_bar_coordinates) / bar_count

    # Bar-area contributions about the gross section centroidal axes.
    steel_ix_mm4 = sum(bar_area_mm2 * bar.y_mm**2 for bar in design.longitudinal_bar_coordinates)
    steel_iy_mm4 = sum(bar_area_mm2 * bar.x_mm**2 for bar in design.longitudinal_bar_coordinates)

    return {
        "bar_count": bar_count,
        "bar_area_mm2": bar_area_mm2,
        "longitudinal_steel_area_mm2": steel_area_mm2,
        "gross_concrete_section_area_mm2": gross_area_mm2,
        "longitudinal_reinforcement_ratio_percent": 100.0 * steel_area_mm2 / gross_area_mm2,
        "bar_group_centroid_x_mm": x_bar_centroid_mm,
        "bar_group_centroid_y_mm": y_bar_centroid_mm,
        "steel_area_second_moment_x_mm4": steel_ix_mm4,
        "steel_area_second_moment_y_mm4": steel_iy_mm4,
    }
