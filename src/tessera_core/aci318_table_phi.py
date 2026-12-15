"""Candidate ACI 318-25 Table 21.2.2 strain-based phi calculation.

Inputs are explicit: this module does not infer yield strain, reinforcement
classification, or material properties. It is isolated from design release
pending review against the licensed ACI CODE-318-25 SI edition.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TransverseReinforcement = Literal["SPIRAL_25_7_3", "OTHER"]


class ACI318TablePhiInput(BaseModel):
    """Explicit inputs for the Table 21.2.2 candidate calculation."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    net_tensile_strain: float = Field(allow_inf_nan=False)
    yield_strain_limit: float = Field(gt=0.0, allow_inf_nan=False)
    transverse_reinforcement: TransverseReinforcement
    use_compression_controlled_phi_in_transition: bool


class ACI318TablePhiResult(BaseModel):
    """Candidate table phi result; not a code-compliance determination."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    net_tensile_strain: float
    yield_strain_limit: float
    tension_controlled_limit: float
    compression_controlled_phi: float
    phi_transition_candidate: float
    phi_applied: float
    classification: Literal[
        "COMPRESSION_CONTROLLED", "TRANSITION", "TENSION_CONTROLLED"
    ]
    transition_lower_phi_permitted: bool
    source_status: Literal["CANDIDATE_FORMULA_NOT_LICENSED_SOURCE_VERIFIED"] = (
        "CANDIDATE_FORMULA_NOT_LICENSED_SOURCE_VERIFIED"
    )
    design_status: Literal["NOT_CODE_APPROVED"] = "NOT_CODE_APPROVED"


def evaluate_aci318_25_table_phi_candidate(
    values: ACI318TablePhiInput,
) -> ACI318TablePhiResult:
    """Evaluate candidate Table 21.2.2 phi from net tensile strain.

    Compression-controlled phi is 0.75 for qualifying spirals and 0.65 for
    other transverse reinforcement. The transition extends from epsilon_ty
    to epsilon_ty + 0.003, with linear interpolation to 0.90.
    """
    phi_cc = (
        0.75 if values.transverse_reinforcement == "SPIRAL_25_7_3" else 0.65
    )
    transition_limit = values.yield_strain_limit + 0.003
    eps_t = values.net_tensile_strain
    eps_ty = values.yield_strain_limit

    if eps_t <= eps_ty:
        classification = "COMPRESSION_CONTROLLED"
        phi_candidate = phi_cc
        phi_applied = phi_cc
    elif eps_t >= transition_limit:
        classification = "TENSION_CONTROLLED"
        phi_candidate = 0.90
        phi_applied = 0.90
    else:
        classification = "TRANSITION"
        ratio = (eps_t - eps_ty) / 0.003
        phi_candidate = phi_cc + (0.90 - phi_cc) * ratio
        phi_applied = (
            phi_cc
            if values.use_compression_controlled_phi_in_transition
            else phi_candidate
        )

    return ACI318TablePhiResult(
        net_tensile_strain=eps_t,
        yield_strain_limit=eps_ty,
        tension_controlled_limit=transition_limit,
        compression_controlled_phi=phi_cc,
        phi_transition_candidate=phi_candidate,
        phi_applied=phi_applied,
        classification=classification,
        transition_lower_phi_permitted=(
            classification == "TRANSITION"
            and values.use_compression_controlled_phi_in_transition
        ),
    )
