"""Candidate ACI 318-25 §21.2.2.3 phi cap, isolated from design release.

This module implements only the axial-strength interpolation cap supplied for
CC-001. It does not calculate Table 21.2.2 phi, balanced axial strength, or
section resistance. Source review against the licensed ACI CODE-318-25 SI
edition is still required; outputs are candidate values, not code approval.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ACI318PhiCapInput(BaseModel):
    """Explicit inputs to the §21.2.2.3 candidate interpolation."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    phi_from_table: float = Field(gt=0.0, le=1.0, allow_inf_nan=False)
    phi_compression_controlled: float = Field(gt=0.0, le=1.0, allow_inf_nan=False)
    nominal_axial_strength_kN: float = Field(gt=0.0, allow_inf_nan=False)
    balanced_nominal_axial_strength_kN: float = Field(gt=0.0, allow_inf_nan=False)
    one_tenth_fc_ag_kN: float = Field(gt=0.0, allow_inf_nan=False)
    nonprestressed_member: bool
    axial_compression: bool


class ACI318PhiCapResult(BaseModel):
    """Candidate capped phi and explicit applicability disposition."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    phi_from_table: float
    phi_axial_cap: float | None
    phi_applied: float
    cap_applied: bool
    applicability: Literal[
        "APPLIED_CANDIDATE",
        "OUTSIDE_AXIAL_INTERVAL",
        "BALANCED_STRENGTH_NOT_ABOVE_THRESHOLD",
        "NOT_NONPRESTRESSED",
        "NOT_AXIAL_COMPRESSION",
    ]
    source_status: Literal["USER_SUPPLIED_FORMULA_NOT_SOURCE_VERIFIED"] = (
        "USER_SUPPLIED_FORMULA_NOT_SOURCE_VERIFIED"
    )
    design_status: Literal["NOT_CODE_APPROVED"] = "NOT_CODE_APPROVED"


def evaluate_aci318_25_phi_cap_candidate(
    values: ACI318PhiCapInput,
) -> ACI318PhiCapResult:
    """Apply the candidate §21.2.2.3 cap to an externally computed table phi.

    For an applicable nonprestressed member under axial compression, when
    0.1 fc' Ag <= Pn <= Pn,bal and Pn,bal > 0.1 fc' Ag, interpolate from
    0.90 at the lower axial threshold to phi_cc at the balanced point.
    """
    if not values.nonprestressed_member:
        return ACI318PhiCapResult(
            phi_from_table=values.phi_from_table,
            phi_axial_cap=None,
            phi_applied=values.phi_from_table,
            cap_applied=False,
            applicability="NOT_NONPRESTRESSED",
        )
    if not values.axial_compression:
        return ACI318PhiCapResult(
            phi_from_table=values.phi_from_table,
            phi_axial_cap=None,
            phi_applied=values.phi_from_table,
            cap_applied=False,
            applicability="NOT_AXIAL_COMPRESSION",
        )

    threshold = values.one_tenth_fc_ag_kN
    balanced = values.balanced_nominal_axial_strength_kN
    pn = values.nominal_axial_strength_kN

    if balanced <= threshold:
        return ACI318PhiCapResult(
            phi_from_table=values.phi_from_table,
            phi_axial_cap=None,
            phi_applied=values.phi_from_table,
            cap_applied=False,
            applicability="BALANCED_STRENGTH_NOT_ABOVE_THRESHOLD",
        )

    if not threshold <= pn <= balanced:
        return ACI318PhiCapResult(
            phi_from_table=values.phi_from_table,
            phi_axial_cap=None,
            phi_applied=values.phi_from_table,
            cap_applied=False,
            applicability="OUTSIDE_AXIAL_INTERVAL",
        )

    ratio = (pn - threshold) / (balanced - threshold)
    phi_cap = 0.90 + (
        values.phi_compression_controlled - 0.90
    ) * ratio
    phi_applied = min(values.phi_from_table, phi_cap)

    return ACI318PhiCapResult(
        phi_from_table=values.phi_from_table,
        phi_axial_cap=phi_cap,
        phi_applied=phi_applied,
        cap_applied=phi_applied < values.phi_from_table,
        applicability="APPLIED_CANDIDATE",
    )
