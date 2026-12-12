"""Independent reference checks for CC-001 input-readiness precheck.

No production precheck helpers are imported. This module reproduces the
geometric metrics and compares them to the submitted precheck result.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping


def independently_recompute_rc_column_precheck(
    design_payload: Mapping[str, Any],
    precheck_payload: Mapping[str, Any],
    *,
    absolute_tolerance: float = 1e-10,
    relative_tolerance: float = 1e-10,
) -> dict[str, Any]:
    """Recompute section/bar metrics and validate the input fingerprint.

    This verifier checks arithmetic and geometric-envelope parity only. It
    does not authenticate evidence references or verify ACI code mechanics.
    """
    if not math.isfinite(absolute_tolerance) or absolute_tolerance < 0:
        raise ValueError("REFERENCE_PRECHECK_INVALID_ABSOLUTE_TOLERANCE")
    if not math.isfinite(relative_tolerance) or relative_tolerance < 0:
        raise ValueError("REFERENCE_PRECHECK_INVALID_RELATIVE_TOLERANCE")

    width = float(design_payload["width_mm"])
    depth = float(design_payload["depth_mm"])
    db = float(design_payload["longitudinal_bar_diameter_mm"])
    link_d = float(design_payload["link_diameter_mm"])
    cover = float(design_payload["nominal_cover_to_link_outer_face_mm"])
    bars = design_payload["longitudinal_bar_coordinates"]
    if not isinstance(bars, (list, tuple)) or len(bars) < 4:
        raise ValueError("REFERENCE_PRECHECK_BAR_LAYOUT_INVALID")

    coordinates = [(float(bar["x_mm"]), float(bar["y_mm"])) for bar in bars]
    if not all(math.isfinite(v) for pair in coordinates for v in pair):
        raise ValueError("REFERENCE_PRECHECK_NONFINITE_BAR_COORDINATE")
    if len(set(coordinates)) != len(coordinates):
        raise ValueError("REFERENCE_PRECHECK_DUPLICATE_BAR_COORDINATE")

    offset = cover + link_d + db / 2.0
    x_limit = width / 2.0 - offset
    y_limit = depth / 2.0 - offset
    if x_limit <= 0 or y_limit <= 0:
        raise ValueError("REFERENCE_PRECHECK_COVER_ENVELOPE_INFEASIBLE")
    if any(abs(x) > x_limit or abs(y) > y_limit for x, y in coordinates):
        raise ValueError("REFERENCE_PRECHECK_BAR_OUTSIDE_COVER_ENVELOPE")

    area_one = math.pi * db * db / 4.0
    steel_area = area_one * len(coordinates)
    gross_area = width * depth
    computed = {
        "bar_count": len(coordinates),
        "bar_area_mm2": area_one,
        "longitudinal_steel_area_mm2": steel_area,
        "gross_section_area_mm2": gross_area,
        "longitudinal_steel_ratio": steel_area / gross_area,
        "reinforcement_x_clearance_limit_mm": x_limit,
        "reinforcement_y_clearance_limit_mm": y_limit,
    }

    canonical = json.dumps(
        dict(design_payload), sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    fingerprint = hashlib.sha256(canonical).hexdigest()
    mismatches = []
    if precheck_payload.get("input_fingerprint") != fingerprint:
        mismatches.append("input_fingerprint")
    if precheck_payload.get("readiness") != "READY_FOR_ENGINEERING_CHECKS":
        mismatches.append("precheck_readiness")
    summary = precheck_payload.get("summary", {})
    if summary.get("verdict") != "PASS":
        mismatches.append("precheck_summary_verdict")
    required_ids = {
        "CC001.PRECHECK.INPUT_SCHEMA",
        "CC001.PRECHECK.SECTION_GEOMETRY",
        "CC001.PRECHECK.CODE_BASIS_REFERENCE",
        "CC001.PRECHECK.LOAD_COMBINATION_REFERENCE",
        "CC001.PRECHECK.RESTRAINT_MODEL_REFERENCE",
        "CC001.PRECHECK.EFFECTIVE_HEIGHT_REFERENCE",
        "CC001.PRECHECK.REINFORCEMENT_LAYOUT_REFERENCE",
        "CC001.PRECHECK.COVER_BASIS_REFERENCE",
        "CC001.PRECHECK.CONCRETE_MATERIAL_REFERENCE",
        "CC001.PRECHECK.REINFORCEMENT_MATERIAL_REFERENCE",
        "CC001.PRECHECK.LATERAL_RESTRAINT_DECLARATION",
    }
    clause_rows = precheck_payload.get("clause_results", [])
    clause_map = {row.get("clause_id"): row for row in clause_rows}
    if set(clause_map) != required_ids or any(
        clause_map[item].get("status") != "PASS" for item in required_ids
    ):
        mismatches.append("precheck_required_clause_results")
    for item in (
        "CC001.PRECHECK.CODE_BASIS_REFERENCE",
        "CC001.PRECHECK.LOAD_COMBINATION_REFERENCE",
        "CC001.PRECHECK.RESTRAINT_MODEL_REFERENCE",
        "CC001.PRECHECK.EFFECTIVE_HEIGHT_REFERENCE",
        "CC001.PRECHECK.REINFORCEMENT_LAYOUT_REFERENCE",
        "CC001.PRECHECK.COVER_BASIS_REFERENCE",
        "CC001.PRECHECK.CONCRETE_MATERIAL_REFERENCE",
        "CC001.PRECHECK.REINFORCEMENT_MATERIAL_REFERENCE",
    ):
        if not clause_map.get(item, {}).get("source_record_id"):
            mismatches.append("precheck_source_reference:" + item)
    supplied = precheck_payload["metrics"]
    for key, expected in computed.items():
        actual = supplied.get(key)
        if actual is None:
            mismatches.append(key)
            continue
        tolerance = absolute_tolerance + relative_tolerance * abs(expected)
        if abs(float(actual) - expected) > tolerance:
            mismatches.append(key)

    return {
        "verified": not mismatches,
        "mismatched_metrics": mismatches,
        "recomputed_metrics": computed,
        "scope": "GEOMETRY_AND_ARITHMETIC_PARITY_ONLY",
        "aci_code_compliance": "NOT_ASSESSED",
    }
