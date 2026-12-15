"""Independent reference for CC-001 geometric slenderness metrics.

This module deliberately does not import the production slenderness evaluator.
It checks only the gross-rectangle radius-of-gyration arithmetic, explicit
axis-specific effective lengths, input fingerprint, and scope labels.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping


def independently_verify_rc_column_geometric_slenderness(
    design_payload: Mapping[str, Any],
    effective_length_payload: Mapping[str, Any],
    result_payload: Mapping[str, Any],
    *,
    absolute_tolerance: float = 1e-10,
    relative_tolerance: float = 1e-10,
) -> dict[str, Any]:
    if (not math.isfinite(absolute_tolerance) or absolute_tolerance < 0
            or not math.isfinite(relative_tolerance) or relative_tolerance < 0):
        raise ValueError("REFERENCE_SLENDERNESS_INVALID_TOLERANCE")

    mismatches: list[str] = []
    try:
        width = float(design_payload["width_mm"])
        depth = float(design_payload["depth_mm"])
        length_x = float(effective_length_payload["effective_length_about_x_mm"])
        length_y = float(effective_length_payload["effective_length_about_y_mm"])
        if not all(math.isfinite(v) and v > 0 for v in (width, depth, length_x, length_y)):
            raise ValueError("REFERENCE_SLENDERNESS_NONPOSITIVE_OR_NONFINITE_INPUT")
        for key in (
            "structural_model_record_id",
            "x_effective_length_basis_record_id",
            "y_effective_length_basis_record_id",
        ):
            if not isinstance(effective_length_payload.get(key), str) or not effective_length_payload[key].strip():
                mismatches.append("missing_provenance:" + key)

        canonical = json.dumps(
            dict(design_payload), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        fingerprint = hashlib.sha256(canonical).hexdigest()

        root12 = math.sqrt(12.0)
        radius_x = depth / root12
        radius_y = width / root12
        expected = {
            "x_axis": {
                "axis": "X",
                "effective_length_mm": length_x,
                "radius_of_gyration_mm": radius_x,
                "effective_length_over_radius": length_x / radius_x,
            },
            "y_axis": {
                "axis": "Y",
                "effective_length_mm": length_y,
                "radius_of_gyration_mm": radius_y,
                "effective_length_over_radius": length_y / radius_y,
            },
        }
        if result_payload.get("design_input_sha256") != fingerprint:
            mismatches.append("design_input_sha256")
        if result_payload.get("classification") != "NOT_ASSESSED_CODE_LIMIT_SOURCE_REQUIRED":
            mismatches.append("classification")
        if result_payload.get("second_order_requirement") != "NOT_ASSESSED":
            mismatches.append("second_order_requirement")
        if result_payload.get("scope") != "GEOMETRIC_RATIO_ONLY_NOT_ACI_COMPLIANCE":
            mismatches.append("scope")

        for axis_key, fields in expected.items():
            supplied_axis = result_payload.get(axis_key)
            if not isinstance(supplied_axis, Mapping):
                mismatches.append(axis_key)
                continue
            for field, expected_value in fields.items():
                actual = supplied_axis.get(field)
                if field == "axis":
                    if actual != expected_value:
                        mismatches.append(axis_key + "." + field)
                    continue
                try:
                    actual_value = float(actual)
                except (TypeError, ValueError):
                    mismatches.append(axis_key + "." + field)
                    continue
                allowance = absolute_tolerance + relative_tolerance * abs(expected_value)
                if not math.isfinite(actual_value) or abs(actual_value - expected_value) > allowance:
                    mismatches.append(axis_key + "." + field)

        return {
            "verified": not mismatches,
            "mismatches": mismatches,
            "recomputed": expected,
            "scope": "INDEPENDENT_GEOMETRIC_ARITHMETIC_PARITY_ONLY",
            "aci_code_compliance": "NOT_ASSESSED",
        }
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        return {
            "verified": False,
            "mismatches": mismatches + ["invalid_input:" + type(exc).__name__],
            "recomputed": {},
            "scope": "INDEPENDENT_GEOMETRIC_ARITHMETIC_PARITY_ONLY",
            "aci_code_compliance": "NOT_ASSESSED",
        }
