"""Restricted W-column compression template with exact axial-demand enclosure.

Scope: one braced W-shape column, axial compression only, AISC 360-22 E3,
non-slender local elements explicitly confirmed. This module is a pilot
integration, not a complete steel-column or system-stability design.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from typing import Any, Mapping

from tessera_core.steel_design import SteelMaterial, SteelSection, check_axial_member

TEMPLATE_ID = "w_col_aisc360_braced"
TEMPLATE_VERSION = "ghrs-scale.template.v0.1"
CLAUSE_ID = "AISC360-22:E3"
SUPPORTED_METHODS = {"LRFD", "ASD"}


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _positive(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}_MUST_BE_NUMERIC")
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name}_MUST_BE_POSITIVE_FINITE")
    return float(value)


def _validate_input(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ValueError("INPUT_MUST_BE_OBJECT")
    required = {
        "template_id", "template_version", "member_id", "method",
        "axial_demand_n", "demand_radius_n", "material", "section",
        "effective_length", "bracing",
    }
    if set(raw) != required:
        raise ValueError("INPUT_FIELDS_MUST_MATCH_TEMPLATE_SCHEMA")
    if raw["template_id"] != TEMPLATE_ID or raw["template_version"] != TEMPLATE_VERSION:
        raise ValueError("UNSUPPORTED_TEMPLATE_OR_VERSION")
    if not isinstance(raw["member_id"], str) or not raw["member_id"].strip():
        raise ValueError("MEMBER_ID_REQUIRED")
    if raw["method"] not in SUPPORTED_METHODS:
        raise ValueError("METHOD_MUST_BE_LRFD_OR_ASD")
    demand = _positive(raw["axial_demand_n"], "AXIAL_DEMAND")
    radius = raw["demand_radius_n"]
    if isinstance(radius, bool) or not isinstance(radius, (int, float)):
        raise ValueError("DEMAND_RADIUS_MUST_BE_NUMERIC")
    if not math.isfinite(radius) or radius < 0:
        raise ValueError("DEMAND_RADIUS_MUST_BE_FINITE_NONNEGATIVE")

    material = raw["material"]
    section = raw["section"]
    length = raw["effective_length"]
    bracing = raw["bracing"]
    if not all(isinstance(x, Mapping) for x in (material, section, length, bracing)):
        raise ValueError("MATERIAL_SECTION_LENGTH_AND_BRACING_MUST_BE_OBJECTS")
    if set(material) != {"designation", "fy_pa", "elastic_modulus_pa"}:
        raise ValueError("MATERIAL_FIELDS_INVALID")
    if set(section) != {
        "designation", "gross_area_m2", "minimum_radius_of_gyration_m",
        "local_elements_confirmed_non_slender",
    }:
        raise ValueError("SECTION_FIELDS_INVALID")
    if set(length) != {"kl_m", "justification"}:
        raise ValueError("EFFECTIVE_LENGTH_FIELDS_INVALID")
    if set(bracing) != {"adequacy_confirmed", "justification"}:
        raise ValueError("BRACING_FIELDS_INVALID")
    for name, obj in (("material", material), ("section", section)):
        if not isinstance(obj["designation"], str) or not obj["designation"].strip():
            raise ValueError(f"{name.upper()}_DESIGNATION_REQUIRED")
    if section["local_elements_confirmed_non_slender"] is not True:
        raise ValueError("LOCAL_SLENDERNESS_NOT_CONFIRMED")
    if bracing["adequacy_confirmed"] is not True:
        raise ValueError("BRACING_ADEQUACY_NOT_CONFIRMED")
    if not isinstance(bracing["justification"], str) or not bracing["justification"].strip():
        raise ValueError("BRACING_JUSTIFICATION_REQUIRED")
    if not isinstance(length["justification"], str) or not length["justification"].strip():
        raise ValueError("EFFECTIVE_LENGTH_JUSTIFICATION_REQUIRED")

    normalized = json.loads(json.dumps(raw, allow_nan=False))
    normalized["axial_demand_n"] = demand
    normalized["demand_radius_n"] = float(radius)
    normalized["material"]["fy_pa"] = _positive(material["fy_pa"], "FY")
    normalized["material"]["elastic_modulus_pa"] = _positive(
        material["elastic_modulus_pa"], "ELASTIC_MODULUS"
    )
    normalized["section"]["gross_area_m2"] = _positive(
        section["gross_area_m2"], "GROSS_AREA"
    )
    normalized["section"]["minimum_radius_of_gyration_m"] = _positive(
        section["minimum_radius_of_gyration_m"], "MINIMUM_RADIUS"
    )
    normalized["effective_length"]["kl_m"] = _positive(length["kl_m"], "KL")
    return normalized


def evaluate_w_col(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Run the existing deterministic E3 calculator and exact GHRS interval gate."""
    try:
        data = _validate_input(raw)
        material = SteelMaterial(
            designation=data["material"]["designation"],
            fy_pa=data["material"]["fy_pa"],
            fu_pa=None,
            elastic_modulus_pa=data["material"]["elastic_modulus_pa"],
        )
        section = SteelSection(
            data["section"]["designation"],
            data["section"]["gross_area_m2"],
            data["section"]["minimum_radius_of_gyration_m"],
        )
        check = check_axial_member(
            member_id=data["member_id"], section=section, material=material,
            axial_force_n=-1.0, method=data["method"],
            effective_length_m=data["effective_length"]["kl_m"],
            local_elements_confirmed_non_slender=True,
        )
        pc = float(check.available_strength_n)
        if not math.isfinite(pc) or pc <= 0.0:
            raise ValueError("AVAILABLE_STRENGTH_INVALID")
        lower = max(0.0, data["axial_demand_n"] - data["demand_radius_n"])
        upper = data["axial_demand_n"] + data["demand_radius_n"]
        dcr_lower = lower / pc
        dcr_upper = upper / pc
        if dcr_upper <= 1.0:
            verdict, reason = "PASS", "ENCLOSED_DCR_UPPER_LE_1"
        elif dcr_lower > 1.0:
            verdict, reason = "FAIL", "ENCLOSED_DCR_LOWER_GT_1"
        else:
            verdict, reason = "ABSTAIN", "CAPACITY_BOUNDARY_CROSSED_REFINEMENT_REQUIRED"
        payload = {
            "template_id": TEMPLATE_ID,
            "template_version": TEMPLATE_VERSION,
            "clause_id": CLAUSE_ID,
            "input": data,
            "input_sha256": _canonical_hash(data),
            "available_strength_n": pc,
            "demand_interval_n": [lower, upper],
            "lipschitz_constant_per_n": 1.0 / pc,
            "dcr_interval": [dcr_lower, dcr_upper],
            "verdict": verdict,
            "reason": reason,
            "production_calculation": {
                "nominal_strength_n": float(check.nominal_strength_n),
                "available_strength_n": pc,
                "calculation": dict(check.calculation),
            },
            "artifact_status": "SHADOW_ONLY",
        }
        payload["manifest_sha256"] = _canonical_hash(payload)
        return payload
    except (TypeError, ValueError, KeyError, OverflowError) as exc:
        return {
            "template_id": TEMPLATE_ID,
            "template_version": TEMPLATE_VERSION,
            "verdict": "ABSTAIN",
            "reason": f"INPUT_OR_EVALUATION_REJECTED:{type(exc).__name__}:{exc}",
            "artifact_status": "SHADOW_ONLY",
        }


def _independent_available_strength(data: Mapping[str, Any]) -> float:
    """Independent E3 calculation; deliberately does not call steel_design."""
    fy = float(data["material"]["fy_pa"])
    elastic_modulus = float(data["material"]["elastic_modulus_pa"])
    area = float(data["section"]["gross_area_m2"])
    radius = float(data["section"]["minimum_radius_of_gyration_m"])
    kl = float(data["effective_length"]["kl_m"])
    slenderness = kl / radius
    fe = math.pi**2 * elastic_modulus / slenderness**2
    fy_over_fe = fy / fe
    fcr = 0.658**fy_over_fe * fy if fy_over_fe <= 2.25 else 0.877 * fe
    nominal = fcr * area
    return 0.90 * nominal if data["method"] == "LRFD" else nominal / 1.67


def verify_w_col_result(result: Mapping[str, Any]) -> dict[str, Any]:
    """CAL-style independent verification of input, capacity, enclosure and manifest."""
    try:
        if not isinstance(result, Mapping) or "manifest_sha256" not in result:
            raise ValueError("MANIFEST_MISSING")
        supplied = dict(result)
        manifest_hash = supplied.pop("manifest_sha256")
        if _canonical_hash(supplied) != manifest_hash:
            raise ValueError("MANIFEST_HASH_MISMATCH")
        if (
            result.get("template_id") != TEMPLATE_ID
            or result.get("template_version") != TEMPLATE_VERSION
            or result.get("clause_id") != CLAUSE_ID
        ):
            raise ValueError("TEMPLATE_OR_CLAUSE_IDENTITY_MISMATCH")
        if result.get("artifact_status") != "SHADOW_ONLY":
            raise ValueError("EVALUATION_ARTIFACT_STATUS_INVALID")
        data = _validate_input(result["input"])
        if _canonical_hash(data) != result.get("input_sha256"):
            raise ValueError("INPUT_HASH_MISMATCH")
        pc = _independent_available_strength(data)
        if not math.isfinite(pc) or pc <= 0.0:
            raise ValueError("INDEPENDENT_CAPACITY_INVALID")
        if not math.isclose(pc, float(result["available_strength_n"]), rel_tol=1e-12, abs_tol=1e-8):
            raise ValueError("AVAILABLE_STRENGTH_MISMATCH")

        # Recompute every reported enclosure and production diagnostic independently.
        lower = max(0.0, data["axial_demand_n"] - data["demand_radius_n"])
        upper = data["axial_demand_n"] + data["demand_radius_n"]
        expected_demand = [lower, upper]
        observed_demand = result["demand_interval_n"]
        if len(observed_demand) != 2 or any(
            not math.isclose(a, float(b), rel_tol=1e-12, abs_tol=1e-8)
            for a, b in zip(expected_demand, observed_demand)
        ):
            raise ValueError("DEMAND_ENCLOSURE_MISMATCH")

        expected_dcr = [lower / pc, upper / pc]
        observed_dcr = result["dcr_interval"]
        if len(observed_dcr) != 2 or any(
            not math.isclose(a, float(b), rel_tol=1e-12, abs_tol=1e-12)
            for a, b in zip(expected_dcr, observed_dcr)
        ):
            raise ValueError("DCR_ENCLOSURE_MISMATCH")
        if not math.isclose(
            1.0 / pc, float(result["lipschitz_constant_per_n"]),
            rel_tol=1e-12, abs_tol=1e-18,
        ):
            raise ValueError("LIPSCHITZ_CONSTANT_MISMATCH")

        fy = data["material"]["fy_pa"]
        elastic_modulus = data["material"]["elastic_modulus_pa"]
        area = data["section"]["gross_area_m2"]
        radius = data["section"]["minimum_radius_of_gyration_m"]
        kl = data["effective_length"]["kl_m"]
        slenderness = kl / radius
        fe = math.pi**2 * elastic_modulus / slenderness**2
        fy_over_fe = fy / fe
        fcr = 0.658**fy_over_fe * fy if fy_over_fe <= 2.25 else 0.877 * fe
        nominal = fcr * area
        factor = 0.90 if data["method"] == "LRFD" else 1.67
        expected_available = factor * nominal if data["method"] == "LRFD" else nominal / factor

        production = result["production_calculation"]
        if not isinstance(production, Mapping):
            raise ValueError("PRODUCTION_CALCULATION_MISSING")
        if not math.isclose(
            expected_available, float(production["available_strength_n"]),
            rel_tol=1e-12, abs_tol=1e-8,
        ) or not math.isclose(
            nominal, float(production["nominal_strength_n"]),
            rel_tol=1e-12, abs_tol=1e-8,
        ):
            raise ValueError("PRODUCTION_STRENGTH_DIAGNOSTICS_MISMATCH")
        calculation = production["calculation"]
        expected_fields = {
            "gross_area_m2": area,
            "minimum_radius_of_gyration_m": radius,
            "effective_length_m": kl,
            "slenderness_KL_over_r": slenderness,
            "elastic_buckling_stress_fe_pa": fe,
            "fy_over_fe": fy_over_fe,
            "critical_stress_fcr_pa": fcr,
            "nominal_compressive_strength_n": nominal,
            "phi_c": 0.90,
            "omega_c": 1.67,
        }
        if not isinstance(calculation, Mapping) or any(
            not math.isclose(
                expected, float(calculation[key]), rel_tol=1e-12, abs_tol=1e-8,
            )
            for key, expected in expected_fields.items()
        ):
            raise ValueError("PRODUCTION_CALCULATION_DIAGNOSTICS_MISMATCH")

        expected_verdict = (
            "PASS" if expected_dcr[1] <= 1.0 else
            "FAIL" if expected_dcr[0] > 1.0 else "ABSTAIN"
        )
        expected_reason = {
            "PASS": "ENCLOSED_DCR_UPPER_LE_1",
            "FAIL": "ENCLOSED_DCR_LOWER_GT_1",
            "ABSTAIN": "CAPACITY_BOUNDARY_CROSSED_REFINEMENT_REQUIRED",
        }[expected_verdict]
        if result.get("verdict") != expected_verdict or result.get("reason") != expected_reason:
            raise ValueError("VERDICT_OR_REASON_MISMATCH")
        return {
            "cal_verdict": "PASS",
            "reason": "INDEPENDENT_E3_AND_ENCLOSURE_MATCH",
            "verified_manifest_sha256": manifest_hash,
            "verified_input_sha256": result["input_sha256"],
        }
    except (TypeError, ValueError, KeyError, OverflowError, ZeroDivisionError) as exc:
        return {
            "cal_verdict": "ABSTAIN",
            "reason": f"INDEPENDENT_VERIFICATION_REJECTED:{type(exc).__name__}:{exc}",
        }


def finalize_w_col_artifact(
    result: Mapping[str, Any],
    cal_evidence: Mapping[str, Any],
    *,
    run_mode: str,
    template_approved_for_pilot: bool,
) -> dict[str, Any]:
    """Stamp artifact state; CAL PASS alone is not EoR/professional approval."""
    if run_mode not in {"shadow", "certified_pilot"}:
        return {"artifact_status": "DRAFT_UNVERIFIED", "reason": "INVALID_RUN_MODE"}
    if type(template_approved_for_pilot) is not bool:
        return {"artifact_status": "DRAFT_UNVERIFIED", "reason": "INVALID_PILOT_APPROVAL_STATUS"}
    if run_mode == "shadow":
        status = "SHADOW_ONLY"
    elif (
        template_approved_for_pilot is True
        and result.get("verdict") == "PASS"
        and cal_evidence.get("cal_verdict") == "PASS"
        and cal_evidence.get("verified_manifest_sha256") == result.get("manifest_sha256")
        and cal_evidence.get("verified_input_sha256") == result.get("input_sha256")
    ):
        # Software verification is not professional/EoR authorization.
        # No CERTIFIED transition exists until a separately verifiable,
        # revision-bound EoR authorization receipt is implemented.
        status = "VERIFIED_PENDING_EOR"
    else:
        status = "DRAFT_UNVERIFIED"
    return {
        "artifact_status": status,
        "professional_approval": "PENDING",
        "pilot_template_approved": template_approved_for_pilot,
        "cal_verdict": cal_evidence.get("cal_verdict", "ABSTAIN"),
        "template_id": TEMPLATE_ID,
        "template_version": TEMPLATE_VERSION,
    }
