"""Independent CAL verifier for the restricted AISC 360-22 E3 W-column template.

This module deliberately does not import the production template/calculator module.
It repeats the input contract and E3 calculation so CAL verifies across a code boundary.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping

from cal import TaskSpec, Verdict, VerificationResult

_TEMPLATE_ID = "w_col_aisc360_braced"
_TEMPLATE_VERSION = "ghrs-scale.template.v0.1"
_CLAUSE_ID = "AISC360-22:E3"
_OPERATION = "steel.w_col.aisc360.e3.evaluate"


def _canonical_hash(value: Any) -> str:
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()





def _observed_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field}_MUST_BE_NUMERIC")
    if not math.isfinite(value):
        raise ValueError(f"{field}_MUST_BE_FINITE")
    return float(value)


def _positive(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field}_MUST_BE_NUMERIC")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field}_MUST_BE_POSITIVE_FINITE")
    return float(value)


def _validate_independent_input(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ValueError("INPUT_MUST_BE_OBJECT")
    required = {
        "template_id", "template_version", "member_id", "method",
        "axial_demand_n", "demand_radius_n", "material", "section",
        "effective_length", "bracing",
    }
    if set(raw) != required:
        raise ValueError("INPUT_FIELDS_MUST_MATCH_TEMPLATE_SCHEMA")
    if raw["template_id"] != _TEMPLATE_ID or raw["template_version"] != _TEMPLATE_VERSION:
        raise ValueError("UNSUPPORTED_TEMPLATE_OR_VERSION")
    if not isinstance(raw["member_id"], str) or not raw["member_id"].strip():
        raise ValueError("MEMBER_ID_REQUIRED")
    if raw["method"] not in {"LRFD", "ASD"}:
        raise ValueError("METHOD_MUST_BE_LRFD_OR_ASD")
    demand = _positive(raw["axial_demand_n"], "AXIAL_DEMAND")
    radius = raw["demand_radius_n"]
    if isinstance(radius, bool) or not isinstance(radius, (int, float)):
        raise ValueError("DEMAND_RADIUS_MUST_BE_NUMERIC")
    if not math.isfinite(radius) or radius < 0:
        raise ValueError("DEMAND_RADIUS_MUST_BE_FINITE_NONNEGATIVE")
    material, section = raw["material"], raw["section"]
    length, bracing = raw["effective_length"], raw["bracing"]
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
    for field, obj in (("MATERIAL", material), ("SECTION", section)):
        if not isinstance(obj["designation"], str) or not obj["designation"].strip():
            raise ValueError(f"{field}_DESIGNATION_REQUIRED")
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


def _independent_e3_strength(data: Mapping[str, Any]) -> tuple[float, dict[str, float]]:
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
    phi_c, omega_c = 0.90, 1.67
    available = phi_c * nominal if data["method"] == "LRFD" else nominal / omega_c
    return available, {
        "gross_area_m2": area,
        "minimum_radius_of_gyration_m": radius,
        "effective_length_m": kl,
        "slenderness_KL_over_r": slenderness,
        "elastic_buckling_stress_fe_pa": fe,
        "fy_over_fe": fy_over_fe,
        "critical_stress_fcr_pa": fcr,
        "nominal_compressive_strength_n": nominal,
        "phi_c": phi_c,
        "omega_c": omega_c,
    }


def _independently_verify_result(result: Mapping[str, Any]) -> dict[str, Any]:
    try:
        if not isinstance(result, Mapping) or "manifest_sha256" not in result:
            raise ValueError("MANIFEST_MISSING")
        body = dict(result)
        manifest_hash = body.pop("manifest_sha256")
        if _canonical_hash(body) != manifest_hash:
            raise ValueError("MANIFEST_HASH_MISMATCH")
        if (
            result.get("template_id") != _TEMPLATE_ID
            or result.get("template_version") != _TEMPLATE_VERSION
            or result.get("clause_id") != _CLAUSE_ID
        ):
            raise ValueError("TEMPLATE_OR_CLAUSE_IDENTITY_MISMATCH")
        if result.get("artifact_status") != "SHADOW_ONLY":
            raise ValueError("EVALUATION_ARTIFACT_STATUS_INVALID")
        data = _validate_independent_input(result["input"])
        input_hash = _canonical_hash(data)
        if input_hash != result.get("input_sha256"):
            raise ValueError("INPUT_HASH_MISMATCH")

        pc, diagnostics = _independent_e3_strength(data)
        if not math.isfinite(pc) or pc <= 0:
            raise ValueError("INDEPENDENT_CAPACITY_INVALID")
        if not math.isclose(
            pc, _observed_number(result["available_strength_n"], "AVAILABLE_STRENGTH"), rel_tol=1e-12, abs_tol=1e-8
        ):
            raise ValueError("AVAILABLE_STRENGTH_MISMATCH")

        lower = max(0.0, data["axial_demand_n"] - data["demand_radius_n"])
        upper = data["axial_demand_n"] + data["demand_radius_n"]
        observed_demand = result["demand_interval_n"]
        if not isinstance(observed_demand, (list, tuple)) or len(observed_demand) != 2 or any(
            not math.isclose(a, _observed_number(b, "DEMAND_ENCLOSURE"), rel_tol=1e-12, abs_tol=1e-8)
            for a, b in zip((lower, upper), observed_demand)
        ):
            raise ValueError("DEMAND_ENCLOSURE_MISMATCH")
        expected_dcr = (lower / pc, upper / pc)
        observed_dcr = result["dcr_interval"]
        if not isinstance(observed_dcr, (list, tuple)) or len(observed_dcr) != 2 or any(
            not math.isclose(a, _observed_number(b, "DCR_ENCLOSURE"), rel_tol=1e-12, abs_tol=1e-12)
            for a, b in zip(expected_dcr, observed_dcr)
        ):
            raise ValueError("DCR_ENCLOSURE_MISMATCH")
        if not math.isclose(
            1.0 / pc, _observed_number(result["lipschitz_constant_per_n"], "LIPSCHITZ_CONSTANT"),
            rel_tol=1e-12, abs_tol=1e-18,
        ):
            raise ValueError("LIPSCHITZ_CONSTANT_MISMATCH")

        production = result["production_calculation"]
        if not isinstance(production, Mapping):
            raise ValueError("PRODUCTION_CALCULATION_MISSING")
        nominal = diagnostics["nominal_compressive_strength_n"]
        if not math.isclose(
            pc, _observed_number(production["available_strength_n"], "PRODUCTION_AVAILABLE_STRENGTH"), rel_tol=1e-12, abs_tol=1e-8
        ) or not math.isclose(
            nominal, _observed_number(production["nominal_strength_n"], "PRODUCTION_NOMINAL_STRENGTH"), rel_tol=1e-12, abs_tol=1e-8
        ):
            raise ValueError("PRODUCTION_STRENGTH_DIAGNOSTICS_MISMATCH")
        observed_calculation = production["calculation"]
        if not isinstance(observed_calculation, Mapping) or any(
            not math.isclose(
                expected, _observed_number(observed_calculation[key], f"PRODUCTION_DIAGNOSTIC_{key}"),
                rel_tol=1e-12, abs_tol=1e-8,
            )
            for key, expected in diagnostics.items()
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
            "verified_input_sha256": input_hash,
        }
    except (TypeError, ValueError, KeyError, OverflowError, ZeroDivisionError) as exc:
        return {
            "cal_verdict": "ABSTAIN",
            "reason": f"INDEPENDENT_VERIFICATION_REJECTED:{type(exc).__name__}:{exc}",
        }


class WColumnVerifier:
    verifier_id = "tessera.w-col-aisc360-e3-independent"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            if task.operation != _OPERATION:
                raise ValueError("UNSUPPORTED_TASK_OPERATION")
            expected_input = task.inputs["w_col_input"]
            result = output["result"]
            if not isinstance(result, Mapping) or dict(result.get("input", {})) != dict(expected_input):
                raise ValueError("TASK_INPUT_RESULT_BINDING_MISMATCH")
            checked = _independently_verify_result(result)
            if checked.get("cal_verdict") != "PASS":
                return VerificationResult(
                    verdict=Verdict.ABSTAIN,
                    verifier_id=self.verifier_id,
                    reason=str(checked.get("reason", "INDEPENDENT_VERIFICATION_REJECTED")),
                    evidence={"verification": checked},
                )
            engineering_verdict = result.get("verdict")
            verdict = {
                "PASS": Verdict.PASS,
                "FAIL": Verdict.FAIL,
                "ABSTAIN": Verdict.ABSTAIN,
            }.get(engineering_verdict)
            if verdict is None:
                return VerificationResult(
                    verdict=Verdict.ABSTAIN,
                    verifier_id=self.verifier_id,
                    reason="ENGINEERING_VERDICT_INVALID",
                    evidence={"verification": checked},
                )
            return VerificationResult(
                verdict=verdict,
                verifier_id=self.verifier_id,
                reason=f"INDEPENDENT_E3_VERIFICATION:{engineering_verdict}",
                evidence={
                    "verification": checked,
                    "template_id": result.get("template_id"),
                    "template_version": result.get("template_version"),
                    "clause_id": result.get("clause_id"),
                    "manifest_sha256": result.get("manifest_sha256"),
                    "input_sha256": result.get("input_sha256"),
                },
            )
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN,
                verifier_id=self.verifier_id,
                reason=f"INDEPENDENT_VERIFIER_INPUT_REJECTED:{type(exc).__name__}:{exc}",
                evidence={"task_input_hash": task.input_hash},
            )
