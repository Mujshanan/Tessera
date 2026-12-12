"""Deterministic nominal P-Mx-My point-cloud sampling.

This is deliberately not an interpolated interaction surface, design envelope,
or code acceptance check. It samples the existing parameterized nominal
section kernel at caller-supplied neutral-axis depths and orientations.
"""
from __future__ import annotations

from math import isfinite

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tessera_core.aci318_section import (
    ACI318NominalSectionResult,
    ACI318SectionParameters,
    evaluate_aci318_nominal_section,
)
from tessera_core.rc_column import RCColumnDesignInput


class ACI318NominalInteractionGrid(BaseModel):
    """Explicit finite sampling grid; values are never silently generated."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    neutral_axis_depths_mm: tuple[float, ...] = Field(min_length=1, max_length=500)
    compression_angles_rad: tuple[float, ...] = Field(min_length=1, max_length=720)

    @model_validator(mode="after")
    def validate_grid(self):
        if any(value <= 0 or not isfinite(value)
               for value in self.neutral_axis_depths_mm):
            raise ValueError("GRID_DEPTHS_MUST_BE_POSITIVE_FINITE")
        if any(not __import__("math").isfinite(value)
               for value in self.compression_angles_rad):
            raise ValueError("GRID_ANGLES_MUST_BE_FINITE")
        if len(set(self.neutral_axis_depths_mm)) != len(self.neutral_axis_depths_mm):
            raise ValueError("GRID_DEPTHS_MUST_BE_UNIQUE")
        if len(set(self.compression_angles_rad)) != len(self.compression_angles_rad):
            raise ValueError("GRID_ANGLES_MUST_BE_UNIQUE")
        if len(self.neutral_axis_depths_mm) * len(self.compression_angles_rad) > 10000:
            raise ValueError("GRID_EXCEEDS_10000_POINTS")
        return self


class ACI318NominalInteractionPoint(BaseModel):
    """One nominal section state, retaining the exact sampling coordinates."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    neutral_axis_depth_mm: float
    compression_angle_rad: float
    result: ACI318NominalSectionResult


class ACI318NominalInteractionCloud(BaseModel):
    """Unfactored nominal point cloud; explicitly not a design envelope."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    status: str = "NOMINAL_POINT_CLOUD_NOT_DESIGN_ENVELOPE"
    parameter_review_status: str
    parameter_source: str
    points: tuple[ACI318NominalInteractionPoint, ...]


def generate_nominal_interaction_cloud(
    design: RCColumnDesignInput,
    *,
    parameters: ACI318SectionParameters,
    grid: ACI318NominalInteractionGrid,
) -> ACI318NominalInteractionCloud:
    """Evaluate every supplied depth-angle pair in stable input order."""
    points = tuple(
        ACI318NominalInteractionPoint(
            neutral_axis_depth_mm=depth,
            compression_angle_rad=angle,
            result=evaluate_aci318_nominal_section(
                design,
                parameters=parameters,
                neutral_axis_depth_mm=depth,
                compression_angle_rad=angle,
            ),
        )
        for depth in grid.neutral_axis_depths_mm
        for angle in grid.compression_angles_rad
    )
    return ACI318NominalInteractionCloud(
        parameter_review_status=parameters.review_status,
        parameter_source=parameters.parameter_source,
        points=points,
    )
