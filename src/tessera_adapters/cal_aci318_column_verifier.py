"""Independent CAL verifier for the bounded RC-column nominal-cloud operation."""
from __future__ import annotations

import json
import math
from typing import Any, Mapping

from cal import TaskSpec, Verdict, VerificationResult
from tessera_core.aci318_interaction import ACI318NominalInteractionGrid
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.rc_column import RCColumnDesignInput
from tessera_core.rc_column_precheck import RCColumnPrecheckResult
from tessera_core.rc_column_precheck_verifier import (
    independently_recompute_rc_column_precheck,
)
from tessera_core.rc_column_slenderness import (
    RCColumnEffectiveLengthEvidence,
    RCColumnGeometricSlendernessResult,
    evaluate_rc_column_geometric_slenderness,
)
from tessera_core.rc_column_slenderness_verifier import (
    independently_verify_rc_column_geometric_slenderness,
)
from tessera_core.aci318_section_verifier import independently_sample_nominal_interaction_cloud


class ACI318NominalCloudVerifier:
    verifier_id = "tessera.rc-column.nominal-cloud-independent-parity"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            inputs = task.inputs
            if "axis_input" in inputs:
                from tessera_core.rc_column_slenderness_units import AxisUnitTaggedInput, normalize_axis_input
                tagged = AxisUnitTaggedInput.model_validate(inputs["axis_input"])
                expected_normalized = normalize_axis_input(tagged)
                if output.get("normalized_axis_input") != expected_normalized:
                    raise ValueError("unit-normalized axis input differs from independent reconstruction")
                return VerificationResult(
                    verdict=Verdict.PASS, verifier_id=self.verifier_id,
                    reason="Unit-tagged slenderness lengths independently normalized to canonical millimetres.",
                    evidence={"verification_scope":"UNIT_NORMALIZATION_PARITY_ONLY",
                              "source_units":expected_normalized["source_units"],
                              "canonical_units":expected_normalized["canonical_units"],
                              "aci_code_compliance":"NOT_ASSESSED",
                              "design_release":"BLOCKED"},
                )
            design = RCColumnDesignInput.model_validate_json(json.dumps(inputs["design"], allow_nan=False))
            parameters = ACI318SectionParameters.model_validate_json(json.dumps(inputs["parameters"], allow_nan=False))
            grid_data = dict(inputs["grid"])
            grid_data["neutral_axis_depths_mm"] = tuple(grid_data["neutral_axis_depths_mm"])
            grid_data["compression_angles_rad"] = tuple(grid_data["compression_angles_rad"])
            grid = ACI318NominalInteractionGrid.model_validate(grid_data)
            absolute = float(inputs["absolute_tolerance"])
            relative = float(inputs["relative_tolerance"])
            if (not math.isfinite(absolute) or absolute < 0
                    or not math.isfinite(relative) or relative < 0):
                raise ValueError("invalid finite non-negative tolerances")
            precheck = RCColumnPrecheckResult.model_validate_json(
                json.dumps(inputs["precheck_result"], allow_nan=False)
            )
            if precheck.summary.verdict != "PASS":
                raise ValueError("CC-001 input-readiness precheck is not PASS")
            precheck_reference = independently_recompute_rc_column_precheck(
                inputs["design"], inputs["precheck_result"],
                absolute_tolerance=absolute, relative_tolerance=relative,
            )
            if not precheck_reference["verified"]:
                raise ValueError("independent CC-001 precheck reference failed")
            if precheck_reference != inputs["precheck_reference"]:
                raise ValueError("CC-001 precheck reference payload mismatch")
            lengths = RCColumnEffectiveLengthEvidence.model_validate_json(
                json.dumps(inputs["effective_length_evidence"], allow_nan=False)
            )
            supplied_slenderness = RCColumnGeometricSlendernessResult.model_validate_json(
                json.dumps(inputs["geometric_slenderness"], allow_nan=False)
            )
            rebuilt_slenderness = evaluate_rc_column_geometric_slenderness(design, lengths)
            if rebuilt_slenderness != supplied_slenderness:
                raise ValueError("CC-001 geometric slenderness production result mismatch")
            slenderness_reference = independently_verify_rc_column_geometric_slenderness(
                inputs["design"], inputs["effective_length_evidence"],
                inputs["geometric_slenderness"],
                absolute_tolerance=absolute, relative_tolerance=relative,
            )
            if not slenderness_reference["verified"]:
                raise ValueError("independent CC-001 geometric slenderness reference failed")
            if slenderness_reference != inputs["geometric_slenderness_reference"]:
                raise ValueError("CC-001 geometric slenderness reference payload mismatch")
            cloud = output["nominal_cloud"]
            if cloud.get("status") != "NOMINAL_POINT_CLOUD_NOT_DESIGN_ENVELOPE":
                raise ValueError("unexpected nominal cloud status")
            points = cloud["points"]
            expected = independently_sample_nominal_interaction_cloud(
                design, alpha1=parameters.alpha1, beta1=parameters.beta1,
                epsilon_cu=parameters.epsilon_cu,
                steel_modulus_mpa=parameters.steel_modulus_mpa,
                neutral_axis_depths_mm=grid.neutral_axis_depths_mm,
                compression_angles_rad=grid.compression_angles_rad,
            )
            if len(points) != len(expected):
                raise ValueError("nominal cloud point count differs from declared grid")
            fields = (
                "pn_kN", "mnx_kNm", "mny_kNm", "concrete_pn_kN", "steel_pn_kN",
                "compression_block_area_mm2", "compression_block_centroid_x_mm",
                "compression_block_centroid_y_mm", "maximum_steel_strain",
                "minimum_steel_strain", "maximum_tensile_steel_strain",
            )
            maxima = {name: 0.0 for name in fields}
            checks = {}
            for index, (actual, reference) in enumerate(zip(points, expected)):
                if (actual["neutral_axis_depth_mm"] != grid.neutral_axis_depths_mm[index // len(grid.compression_angles_rad)]
                        or actual["compression_angle_rad"] != grid.compression_angles_rad[index % len(grid.compression_angles_rad)]):
                    raise ValueError("point order or sampling coordinates differ from declared grid")
                result = actual["result"]
                for name in fields:
                    a, b = float(result[name]), float(reference[name])
                    if not math.isfinite(a) or not math.isfinite(b):
                        raise ValueError(f"non-finite field: {name}")
                    error = abs(a - b)
                    maxima[name] = max(maxima[name], error)
                    allowance = absolute + relative * max(abs(a), abs(b))
                    checks[name] = checks.get(name, True) and error <= allowance
            passed = all(checks.values()) and cloud.get("parameter_review_status") == parameters.review_status
            evidence = {
                "verification_scope": "INDEPENDENT_NOMINAL_POINT_CLOUD_NUMERICAL_PARITY",
                "checks": {name: {"passed": value, "max_abs_error": maxima[name]} for name, value in checks.items()},
                "point_count": len(points),
                "precheck_reference_verified": True,
                "precheck_scope": "INPUT_READINESS_ONLY_NOT_CODE_COMPLIANCE",
                "geometric_slenderness_reference_verified": True,
                "geometric_slenderness_scope": "GEOMETRIC_RATIO_ONLY_NOT_ACI_COMPLIANCE",
                "second_order_requirement": "NOT_ASSESSED",
                "absolute_tolerance": absolute,
                "relative_tolerance": relative,
                "input_hash": task.input_hash,
                "calculation_status": "NOMINAL_ONLY_NOT_CODE_APPROVED",
                "aci_code_compliance": "NOT_ASSESSED",
                "engineer_approval": "REQUIRED",
            }
            return VerificationResult(
                verdict=Verdict.PASS if passed else Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason=("Independent nominal RC-column point-cloud parity passed."
                        if passed else "Independent nominal RC-column point-cloud parity failed."),
                evidence=evidence,
            )
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN, verifier_id=self.verifier_id,
                reason=f"RC-column nominal-cloud verification rejected input: {type(exc).__name__}: {exc}",
                evidence={"verification_scope": "INDEPENDENT_NOMINAL_POINT_CLOUD_NUMERICAL_PARITY",
                          "aci_code_compliance": "NOT_ASSESSED"},
            )
