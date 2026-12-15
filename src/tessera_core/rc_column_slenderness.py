"""Geometry-only column slenderness metrics for CC-001.

This module computes effective-length/radius-of-gyration ratios from explicit,
axis-specific effective lengths. It does not classify a member under ACI 318,
decide whether second-order effects may be neglected, or calculate moment
magnification. Effective lengths and their provenance must be supplied by the
structural model; they are never inferred here.
"""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tessera_core.rc_column import RCColumnDesignInput


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class RCColumnEffectiveLengthEvidence(StrictModel):
    """Axis-specific effective lengths with explicit source-record references."""

    schema_id: Literal["CC001-EFFECTIVE-LENGTH-EVIDENCE-0.1"] = (
        "CC001-EFFECTIVE-LENGTH-EVIDENCE-0.1"
    )
    effective_length_about_x_mm: float = Field(gt=0, allow_inf_nan=False)
    effective_length_about_y_mm: float = Field(gt=0, allow_inf_nan=False)
    structural_model_record_id: str = Field(min_length=1)
    x_effective_length_basis_record_id: str = Field(min_length=1)
    y_effective_length_basis_record_id: str = Field(min_length=1)


class AxisGeometricSlenderness(StrictModel):
    axis: Literal["X", "Y"]
    effective_length_mm: float = Field(gt=0, allow_inf_nan=False)
    radius_of_gyration_mm: float = Field(gt=0, allow_inf_nan=False)
    effective_length_over_radius: float = Field(gt=0, allow_inf_nan=False)


class RCColumnGeometricSlendernessResult(StrictModel):
    schema_id: Literal["CC001-GEOMETRIC-SLENDERNESS-0.1"] = (
        "CC001-GEOMETRIC-SLENDERNESS-0.1"
    )
    design_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    x_axis: AxisGeometricSlenderness
    y_axis: AxisGeometricSlenderness
    classification: Literal["NOT_ASSESSED_CODE_LIMIT_SOURCE_REQUIRED"] = (
        "NOT_ASSESSED_CODE_LIMIT_SOURCE_REQUIRED"
    )
    second_order_requirement: Literal["NOT_ASSESSED"] = "NOT_ASSESSED"
    scope: Literal["GEOMETRIC_RATIO_ONLY_NOT_ACI_COMPLIANCE"] = (
        "GEOMETRIC_RATIO_ONLY_NOT_ACI_COMPLIANCE"
    )


def evaluate_rc_column_geometric_slenderness(
    design: RCColumnDesignInput,
    evidence: RCColumnEffectiveLengthEvidence,
) -> RCColumnGeometricSlendernessResult:
    """Compute geometric ratios using explicit axis-specific effective lengths.

    For a rectangular gross section, r_x = depth/sqrt(12) and
    r_y = width/sqrt(12). These are gross-section geometric properties only.
    No ACI threshold, stiffness reduction, sway decision, or magnification is
    applied.
    """
    root12 = math.sqrt(12.0)
    radius_x = design.depth_mm / root12
    radius_y = design.width_mm / root12
    ratio_x = evidence.effective_length_about_x_mm / radius_x
    ratio_y = evidence.effective_length_about_y_mm / radius_y

    return RCColumnGeometricSlendernessResult(
        design_input_sha256=design.fingerprint(),
        x_axis=AxisGeometricSlenderness(
            axis="X",
            effective_length_mm=evidence.effective_length_about_x_mm,
            radius_of_gyration_mm=radius_x,
            effective_length_over_radius=ratio_x,
        ),
        y_axis=AxisGeometricSlenderness(
            axis="Y",
            effective_length_mm=evidence.effective_length_about_y_mm,
            radius_of_gyration_mm=radius_y,
            effective_length_over_radius=ratio_y,
        ),
    )
