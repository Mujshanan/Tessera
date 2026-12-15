"""Independent arithmetic reference for §6.2.5.1 screening."""
from __future__ import annotations

import math


def independently_verify_axis_slenderness(input_payload: dict, result_payload: dict) -> dict:
    mismatches = []
    try:
        method = input_payload["radius_method"]
        if method == "IG_OVER_AG":
            radius = math.sqrt(input_payload["gross_I_mm4"] / input_payload["gross_A_mm2"])
        elif method == "RECTANGULAR_030H":
            radius = 0.30 * input_payload["dimension_in_axis_direction_mm"]
        elif method == "CIRCULAR_025D":
            radius = 0.25 * input_payload["diameter_mm"]
        else:
            return {"verified": False, "mismatches": ["unknown_radius_method"]}
        slenderness = input_payload["effective_length_factor"] * input_payload["unsupported_length_mm"] / radius
        mratio = input_payload["end_moment_1_kNm"] / input_payload["end_moment_2_kNm"]
        branch = input_payload["frame_classification"]
        reasons = []
        limit = None
        status = "ABSTAIN"
        if input_payload["transverse_load_between_supports"]:
            reasons = ["SLENDERNESS_TRANSVERSE_LOAD_RULE_REQUIRES_REVIEW"]
        elif branch == "BRACED" and mratio < -0.5:
            reasons = ["SLENDERNESS_MOMENT_RATIO_LOWER_BOUND_REQUIRES_REVIEW"]
        else:
            limit = 22.0 if branch == "SWAY" else min(34.0 + 12.0 * mratio, 40.0)
            status = "SCREENED_NEGLECT" if slenderness <= limit else "SECOND_ORDER_REQUIRED"
        expected = {
            "axis": input_payload["axis"], "status": status,
            "slenderness_ratio": slenderness, "radius_of_gyration_mm": radius,
            "moment_ratio": mratio, "governing_limit": limit,
            "branch": branch, "reason_codes": reasons,
        }
        for key, value in expected.items():
            actual = result_payload.get(key)
            if isinstance(value, float):
                if not isinstance(actual, (int, float)) or not math.isclose(actual, value, rel_tol=1e-12, abs_tol=1e-12):
                    mismatches.append(key)
            elif actual != value:
                mismatches.append(key)
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        mismatches.append("malformed_or_invalid_input")
    return {"verified": not mismatches, "mismatches": mismatches,
            "scope": "INDEPENDENT_ARITHMETIC_PARITY_ONLY",
            "aci_code_compliance": "NOT_ASSESSED"}
