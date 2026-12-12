"""Independent pointwise phi reconciliation and hash-bound evidence.

This is a numerical differential check of candidate formulas only. It does
not verify ACI clause applicability, licensed source values, or design release.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tessera_core.aci318_balanced import ACI318BalancedPhiInputs
from tessera_core.aci318_design_phi import (
    ACI318CloudDesignPhiResult,
    ACI318PointDesignPhiInput,
)
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.aci318_section_verifier import independently_evaluate_aci_nominal_section
from tessera_core.rc_column import RCColumnDesignInput


def _hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    return sha256(raw).hexdigest()


def _close(actual: float, expected: float, atol: float, rtol: float) -> tuple[bool, float]:
    if not math.isfinite(actual) or not math.isfinite(expected):
        return False, float("inf")
    error = abs(actual - expected)
    return error <= atol + rtol * max(abs(actual), abs(expected)), error


def _reference_phi(eps_t: float, eps_ty: float, phi_cc: float,
                   pn: float, pn_bal: float, threshold: float,
                   nonprestressed: bool, compression: bool,
                   lower_phi_in_transition: bool) -> dict[str, float | str | bool | None]:
    transition_end = eps_ty + 0.003
    if eps_t <= eps_ty:
        classification, phi_table = "COMPRESSION_CONTROLLED", phi_cc
    elif eps_t >= transition_end:
        classification, phi_table = "TENSION_CONTROLLED", 0.90
    else:
        classification = "TRANSITION"
        phi_table = phi_cc if lower_phi_in_transition else (
            phi_cc + (0.90 - phi_cc) * ((eps_t - eps_ty) / 0.003)
        )

    cap = None
    applicability = "APPLIED_CANDIDATE"
    applied = phi_table
    if not nonprestressed:
        applicability = "NOT_NONPRESTRESSED"
    elif not compression:
        applicability = "NOT_AXIAL_COMPRESSION"
    elif pn_bal <= threshold:
        applicability = "BALANCED_STRENGTH_NOT_ABOVE_THRESHOLD"
    elif pn < threshold or pn > pn_bal:
        applicability = "OUTSIDE_AXIAL_INTERVAL"
    else:
        cap = 0.90 + (phi_cc - 0.90) * ((pn - threshold) / (pn_bal - threshold))
        applied = min(phi_table, cap)
    return {
        "classification": classification,
        "phi_table": phi_table,
        "phi_cap": cap,
        "phi_applied": applied,
        "applicability": applicability,
    }


class ACI318PhiCloudEvidence(BaseModel):
    """Hash-bound parity record for candidate pointwise phi calculations."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_id: Literal["TESSERA-ACI318-PHI-CLOUD-EVIDENCE-0.1"] = (
        "TESSERA-ACI318-PHI-CLOUD-EVIDENCE-0.1"
    )
    verification_status: Literal["PASS", "FAIL"]
    verification_scope: Literal["INDEPENDENT_POINTWISE_CANDIDATE_PHI_PARITY"] = (
        "INDEPENDENT_POINTWISE_CANDIDATE_PHI_PARITY"
    )
    design_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    section_parameters_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    nominal_cloud_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    phi_assumptions_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    balanced_inputs_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    production_phi_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    independent_phi_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    point_count: int = Field(ge=1)
    balanced_direction_count: int = Field(ge=0)
    absolute_tolerance: float = Field(ge=0, allow_inf_nan=False)
    relative_tolerance: float = Field(ge=0, allow_inf_nan=False)
    maximum_absolute_errors: dict[str, float]
    calculation_status: Literal["CANDIDATE_NOT_CODE_APPROVED"] = (
        "CANDIDATE_NOT_CODE_APPROVED"
    )
    source_review_status: Literal["LICENSED_ACI_REVIEW_REQUIRED"] = (
        "LICENSED_ACI_REVIEW_REQUIRED"
    )


def verify_pointwise_phi_candidate(
    design: RCColumnDesignInput,
    *,
    parameters: ACI318SectionParameters,
    cloud,
    assumptions: ACI318PointDesignPhiInput,
    production,
    absolute_tolerance: float = 1e-10,
    relative_tolerance: float = 1e-10,
) -> ACI318PhiCloudEvidence:
    """Independently recalculate every point and every supplied balanced state."""
    if (not math.isfinite(absolute_tolerance) or absolute_tolerance < 0
            or not math.isfinite(relative_tolerance) or relative_tolerance < 0):
        raise ValueError("PHI_EVIDENCE_TOLERANCES_MUST_BE_NONNEGATIVE_FINITE")
    if len(cloud.points) != len(production.points) or not cloud.points:
        raise ValueError("PHI_CLOUD_AND_PRODUCTION_POINT_COUNTS_MUST_MATCH")

    directional = {x.compression_angle_rad: x
                    for x in assumptions.directional_balanced_inputs}
    if len(directional) != len(assumptions.directional_balanced_inputs):
        raise ValueError("DUPLICATE_DIRECTIONAL_BALANCED_ANGLE_IN_EVIDENCE")
    cloud_angles = {x.compression_angle_rad for x in cloud.points}
    if directional and set(directional) != cloud_angles:
        raise ValueError("DIRECTIONAL_BALANCED_INPUTS_MUST_EXACTLY_MATCH_CLOUD_ANGLES")

    errors: dict[str, float] = {
        "phi_table": 0.0, "phi_cap": 0.0, "phi_applied": 0.0,
        "balanced_axial_strength": 0.0, "balanced_depth": 0.0,
        "balanced_extreme_tension_distance": 0.0, "balanced_yield_strain": 0.0,
    }
    independent_rows = []
    passed = production.point_count == len(cloud.points)

    # Independently reconstruct balanced mechanics, not just the final scalar phi.
    balanced_reference = {}
    for angle, item in directional.items():
        ux, uy = math.cos(angle), math.sin(angle)
        norm = math.hypot(ux, uy)
        ux, uy = ux / norm, uy / norm
        corners = [(-design.width_mm / 2, -design.depth_mm / 2),
                   (design.width_mm / 2, -design.depth_mm / 2),
                   (design.width_mm / 2, design.depth_mm / 2),
                   (-design.width_mm / 2, design.depth_mm / 2)]
        support = max(ux * x + uy * y for x, y in corners)
        d_t = max(support - (ux * bar.x_mm + uy * bar.y_mm)
                  for bar in design.longitudinal_bar_coordinates)
        eps_ty = (design.reinforcement_specified_yield_strength_mpa
                  / parameters.steel_modulus_mpa)
        c_bal = parameters.epsilon_cu * d_t / (parameters.epsilon_cu + eps_ty)
        ref = independently_evaluate_aci_nominal_section(
            design, alpha1=parameters.alpha1, beta1=parameters.beta1,
            epsilon_cu=parameters.epsilon_cu,
            steel_modulus_mpa=parameters.steel_modulus_mpa,
            neutral_axis_depth_mm=c_bal, compression_angle_rad=angle,
        )
        balanced_reference[angle] = {
            "depth": c_bal, "distance": d_t, "yield_strain": eps_ty,
            "pn": ref["pn_kN"],
        }
        for key, actual, expected in (
            ("balanced_depth", item.balanced_neutral_axis_depth_mm, c_bal),
            ("balanced_extreme_tension_distance", item.extreme_tension_bar_distance_mm, d_t),
            ("balanced_yield_strain", item.yield_strain_limit_candidate, eps_ty),
            ("balanced_axial_strength", item.balanced_nominal_axial_strength_kN_candidate,
             ref["pn_kN"]),
        ):
            ok, err = _close(float(actual), float(expected), absolute_tolerance, relative_tolerance)
            errors[key] = max(errors[key], err)
            passed = passed and ok

    for index, (point, actual) in enumerate(zip(cloud.points, production.points, strict=True)):
        angle = point.compression_angle_rad
        balanced = directional.get(angle)
        eps_ty = (balanced.yield_strain_limit_candidate if balanced is not None
                  else assumptions.yield_strain_limit)
        pn_bal = (balanced.balanced_nominal_axial_strength_kN_candidate if balanced is not None
                  else assumptions.balanced_nominal_axial_strength_kN)
        threshold = (balanced.one_tenth_fc_ag_kN_candidate if balanced is not None
                     else assumptions.one_tenth_fc_ag_kN)
        phi_cc = 0.75 if assumptions.transverse_reinforcement == "SPIRAL_25_7_3" else 0.65
        expected = _reference_phi(
            point.result.maximum_tensile_steel_strain, eps_ty, phi_cc,
            point.result.pn_kN, pn_bal, threshold,
            assumptions.nonprestressed_member, point.result.pn_kN > 0,
            assumptions.use_compression_controlled_phi_in_transition,
        )
        checks = (
            ("phi_table", actual.table_phi.phi_applied, expected["phi_table"]),
            ("phi_applied", actual.phi_applied_candidate, expected["phi_applied"]),
        )
        for name, value, reference in checks:
            ok, err = _close(float(value), float(reference), absolute_tolerance, relative_tolerance)
            errors[name] = max(errors[name], err)
            passed = passed and ok
        if actual.axial_cap.phi_axial_cap is None:
            if expected["phi_cap"] is not None:
                passed = False
        else:
            if expected["phi_cap"] is None:
                passed = False
            else:
                ok, err = _close(actual.axial_cap.phi_axial_cap, float(expected["phi_cap"]),
                                 absolute_tolerance, relative_tolerance)
                errors["phi_cap"] = max(errors["phi_cap"], err)
                passed = passed and ok
        if actual.table_phi.classification != expected["classification"]:
            passed = False
        if actual.axial_cap.applicability != expected["applicability"]:
            passed = False
        independent_rows.append({
            "point_index": index, "angle": angle, "eps_t": point.result.maximum_tensile_steel_strain,
            **expected,
        })

    design_payload = design.model_dump(mode="json")
    parameter_payload = parameters.model_dump(mode="json")
    cloud_payload = cloud.model_dump(mode="json")
    assumptions_payload = assumptions.model_dump(mode="json")
    balanced_payload = [x.model_dump(mode="json") for x in assumptions.directional_balanced_inputs]
    production_payload = production.model_dump(mode="json")
    evidence_basis = {
        "schema_id": "TESSERA-ACI318-PHI-CLOUD-EVIDENCE-0.1",
        "verification_status": "PASS" if passed else "FAIL",
        "verification_scope": "INDEPENDENT_POINTWISE_CANDIDATE_PHI_PARITY",
        "design_input_sha256": _hash(design_payload),
        "section_parameters_sha256": _hash(parameter_payload),
        "nominal_cloud_sha256": _hash(cloud_payload),
        "phi_assumptions_sha256": _hash(assumptions_payload),
        "balanced_inputs_sha256": _hash(balanced_payload),
        "production_phi_sha256": _hash(production_payload),
        "independent_phi_sha256": _hash(independent_rows),
        "point_count": len(cloud.points),
        "balanced_direction_count": len(directional),
        "absolute_tolerance": absolute_tolerance,
        "relative_tolerance": relative_tolerance,
        "maximum_absolute_errors": errors,
        "calculation_status": "CANDIDATE_NOT_CODE_APPROVED",
        "source_review_status": "LICENSED_ACI_REVIEW_REQUIRED",
    }
    return ACI318PhiCloudEvidence(
        **evidence_basis, evidence_sha256=_hash(evidence_basis)
    )
