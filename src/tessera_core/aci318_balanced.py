"""Mechanics-derived candidate inputs for the ACI column phi workflow.

The outputs are explicitly candidate-only. They do not establish that the
selected balanced-point definition or phi provision applies to a project.
"""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tessera_core.aci318_section import (
    ACI318SectionParameters,
    evaluate_aci318_nominal_section,
)
from tessera_core.rc_column import RCColumnDesignInput


class ACI318BalancedPhiInputs(BaseModel):
    """Derived values for one compression direction; not code-approved."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    compression_angle_rad: float
    yield_strain_limit_candidate: float = Field(gt=0.0)
    gross_area_mm2: float = Field(gt=0.0)
    one_tenth_fc_ag_kN_candidate: float = Field(gt=0.0)
    extreme_tension_bar_distance_mm: float = Field(gt=0.0)
    balanced_neutral_axis_depth_mm: float = Field(gt=0.0)
    balanced_nominal_axial_strength_kN_candidate: float
    status: Literal["MECHANICS_DERIVED_CANDIDATE_NOT_CODE_APPROVED"] = (
        "MECHANICS_DERIVED_CANDIDATE_NOT_CODE_APPROVED"
    )
    source_review_status: Literal["REQUIRES_LICENSED_ACI_AND_MATERIAL_REVIEW"] = (
        "REQUIRES_LICENSED_ACI_AND_MATERIAL_REVIEW"
    )


def derive_aci318_balanced_phi_inputs_candidate(
    design: RCColumnDesignInput,
    *,
    parameters: ACI318SectionParameters,
    compression_angle_rad: float,
) -> ACI318BalancedPhiInputs:
    """Derive fy/Es, 0.1fc'Ag, and the balanced Pn for one direction.

    The balanced neutral-axis depth is obtained by setting the most tensile
    longitudinal-bar strain to -fy/Es under the section kernel's plane-section
    strain field. The resulting nominal Pn is evaluated by that same kernel.
    Independent verification is required before this is used beyond R&D.
    """
    if not math.isfinite(compression_angle_rad):
        raise ValueError("COMPRESSION_ANGLE_MUST_BE_FINITE")

    yield_strain = (
        design.reinforcement_specified_yield_strength_mpa
        / parameters.steel_modulus_mpa
    )
    nx = math.cos(compression_angle_rad)
    ny = math.sin(compression_angle_rad)
    norm = math.hypot(nx, ny)
    nx, ny = nx / norm, ny / norm
    support = max(
        nx * x + ny * y
        for x, y in (
            (-design.width_mm / 2.0, -design.depth_mm / 2.0),
            ( design.width_mm / 2.0, -design.depth_mm / 2.0),
            ( design.width_mm / 2.0,  design.depth_mm / 2.0),
            (-design.width_mm / 2.0,  design.depth_mm / 2.0),
        )
    )
    extreme_tension_distance = max(
        support - (nx * bar.x_mm + ny * bar.y_mm)
        for bar in design.longitudinal_bar_coordinates
    )
    if extreme_tension_distance <= 0.0:
        raise ValueError("EXTREME_TENSION_BAR_DISTANCE_MUST_BE_POSITIVE")

    balanced_depth = (
        parameters.epsilon_cu * extreme_tension_distance
        / (parameters.epsilon_cu + yield_strain)
    )
    balanced = evaluate_aci318_nominal_section(
        design,
        parameters=parameters,
        neutral_axis_depth_mm=balanced_depth,
        compression_angle_rad=compression_angle_rad,
    )
    gross_area = design.width_mm * design.depth_mm
    threshold = (
        0.1
        * design.concrete_specified_compressive_strength_mpa
        * gross_area
        / 1000.0
    )
    return ACI318BalancedPhiInputs(
        compression_angle_rad=compression_angle_rad,
        yield_strain_limit_candidate=yield_strain,
        gross_area_mm2=gross_area,
        one_tenth_fc_ag_kN_candidate=threshold,
        extreme_tension_bar_distance_mm=extreme_tension_distance,
        balanced_neutral_axis_depth_mm=balanced_depth,
        balanced_nominal_axial_strength_kN_candidate=balanced.pn_kN,
    )
