"""Candidate composition of Table 21.2.2 phi and §21.2.2.3 axial cap.

This evaluates phi point-by-point over an existing nominal interaction cloud.
It does not construct a design-strength envelope or authorize code compliance.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tessera_core.aci318_balanced import ACI318BalancedPhiInputs

from tessera_core.aci318_interaction import ACI318NominalInteractionCloud
from tessera_core.aci318_phi import (
    ACI318PhiCapInput,
    ACI318PhiCapResult,
    evaluate_aci318_25_phi_cap_candidate,
)
from tessera_core.aci318_table_phi import (
    ACI318TablePhiInput,
    ACI318TablePhiResult,
    evaluate_aci318_25_table_phi_candidate,
)


class ACI318PointDesignPhiInput(BaseModel):
    """Explicit assumptions shared across points in one section cloud."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    yield_strain_limit: float = Field(gt=0.0, allow_inf_nan=False)
    transverse_reinforcement: Literal["SPIRAL_25_7_3", "OTHER"]
    use_compression_controlled_phi_in_transition: bool
    balanced_nominal_axial_strength_kN: float = Field(gt=0.0, allow_inf_nan=False)
    one_tenth_fc_ag_kN: float = Field(gt=0.0, allow_inf_nan=False)
    directional_balanced_inputs: tuple[ACI318BalancedPhiInputs, ...] = ()
    nonprestressed_member: bool


class ACI318PointDesignPhiResult(BaseModel):
    """One point's table phi and axial-capped phi, both candidate only."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    point_index: int = Field(ge=0)
    neutral_axis_depth_mm: float
    compression_angle_rad: float
    nominal_axial_strength_kN: float
    net_tensile_strain: float
    table_phi: ACI318TablePhiResult
    axial_cap: ACI318PhiCapResult
    phi_applied_candidate: float
    status: Literal["CANDIDATE_NOT_CODE_APPROVED"] = "CANDIDATE_NOT_CODE_APPROVED"


class ACI318CloudDesignPhiResult(BaseModel):
    """Pointwise phi values; deliberately not a design interaction envelope."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    status: Literal["POINTWISE_PHI_CANDIDATE_NOT_DESIGN_ENVELOPE"] = (
        "POINTWISE_PHI_CANDIDATE_NOT_DESIGN_ENVELOPE"
    )
    point_count: int = Field(ge=1)
    points: tuple[ACI318PointDesignPhiResult, ...]
    design_status: Literal["NOT_CODE_APPROVED"] = "NOT_CODE_APPROVED"


def evaluate_aci318_25_cloud_phi_candidate(
    cloud: ACI318NominalInteractionCloud,
    *,
    assumptions: ACI318PointDesignPhiInput,
) -> ACI318CloudDesignPhiResult:
    """Compose table phi and axial cap for every point in stable cloud order."""
    if not cloud.points:
        raise ValueError("NOMINAL_INTERACTION_CLOUD_MUST_NOT_BE_EMPTY")

    rows = []
    directional = {item.compression_angle_rad: item for item in assumptions.directional_balanced_inputs}
    if len(directional) != len(assumptions.directional_balanced_inputs):
        raise ValueError("DUPLICATE_DIRECTIONAL_BALANCED_COMPRESSION_ANGLE")

    for index, point in enumerate(cloud.points):
        section = point.result
        balanced = None
        if assumptions.directional_balanced_inputs:
            balanced = directional.get(point.compression_angle_rad)
            if balanced is None:
                raise ValueError("MISSING_DIRECTIONAL_BALANCED_INPUT_FOR_COMPRESSION_ANGLE")
        yield_strain_limit = balanced.yield_strain_limit_candidate if balanced is not None else assumptions.yield_strain_limit
        balanced_axial_strength = balanced.balanced_nominal_axial_strength_kN_candidate if balanced is not None else assumptions.balanced_nominal_axial_strength_kN
        one_tenth_fc_ag = balanced.one_tenth_fc_ag_kN_candidate if balanced is not None else assumptions.one_tenth_fc_ag_kN
        table_phi = evaluate_aci318_25_table_phi_candidate(
            ACI318TablePhiInput(
                net_tensile_strain=section.maximum_tensile_steel_strain,
                yield_strain_limit=yield_strain_limit,
                transverse_reinforcement=assumptions.transverse_reinforcement,
                use_compression_controlled_phi_in_transition=(
                    assumptions.use_compression_controlled_phi_in_transition
                ),
            )
        )
        axial_cap = evaluate_aci318_25_phi_cap_candidate(
            ACI318PhiCapInput(
                phi_from_table=table_phi.phi_applied,
                phi_compression_controlled=(
                    table_phi.compression_controlled_phi
                ),
                nominal_axial_strength_kN=section.pn_kN,
                balanced_nominal_axial_strength_kN=balanced_axial_strength,
                one_tenth_fc_ag_kN=one_tenth_fc_ag,
                nonprestressed_member=assumptions.nonprestressed_member,
                axial_compression=section.pn_kN > 0.0,
            )
        )
        rows.append(
            ACI318PointDesignPhiResult(
                point_index=index,
                neutral_axis_depth_mm=point.neutral_axis_depth_mm,
                compression_angle_rad=point.compression_angle_rad,
                nominal_axial_strength_kN=section.pn_kN,
                net_tensile_strain=section.maximum_tensile_steel_strain,
                table_phi=table_phi,
                axial_cap=axial_cap,
                phi_applied_candidate=axial_cap.phi_applied,
            )
        )

    return ACI318CloudDesignPhiResult(
        point_count=len(rows),
        points=tuple(rows),
    )
