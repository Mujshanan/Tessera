"""Cross-field validation for compact sweep-level run telemetry.

JSON Schema handles structural types and ranges. This module enforces arithmetic
invariants that JSON Schema cannot express portably. Qualification status is
reported separately from record validity so unfavorable runs remain loggable.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any


def fallback_economics_qualify(p_fb: float, p_fb_star: float) -> bool:
    """Return whether the strict fallback break-even condition is satisfied."""
    return p_fb < p_fb_star


def validate_run_telemetry(record: Mapping[str, Any]) -> list[str]:
    """Return structural cross-field errors; empty means arithmetic checks pass.

    Validate field types/ranges separately against the JSON Schema. A failed
    break-even condition is an unfavorable measurement, not a malformed record.
    """
    errors: list[str] = []
    timing = record.get("timing")
    compute = record.get("compute")
    escalations = record.get("escalations")
    quality = record.get("quality_and_rework")

    for name, value in (("timing", timing), ("compute", compute),
                        ("escalations", escalations), ("quality_and_rework", quality)):
        if not isinstance(value, Mapping):
            errors.append(f"{name} must be an object")
    if errors:
        return errors

    used = compute.get("exact_runs_used")
    baseline = compute.get("exact_runs_baseline")
    saved = compute.get("exact_runs_saved")
    saved_pct = compute.get("exact_runs_saved_pct")

    if all(isinstance(v, int) and not isinstance(v, bool) for v in (used, baseline, saved)):
        if baseline <= 0:
            errors.append("exact_runs_baseline must be positive")
        else:
            expected_saved = baseline - used
            if saved != expected_saved:
                errors.append("exact_runs_saved must equal exact_runs_baseline - exact_runs_used")
            if isinstance(saved_pct, (int, float)) and not isinstance(saved_pct, bool):
                expected_pct = expected_saved / baseline
                if not math.isclose(float(saved_pct), expected_pct, rel_tol=0.0, abs_tol=5e-5):
                    errors.append("exact_runs_saved_pct must equal exact_runs_saved / exact_runs_baseline")
            else:
                errors.append("exact_runs_saved_pct must be numeric")
    else:
        errors.append("exact run counts must be integers")

    p_fb = compute.get("p_fb")
    p_fb_star = compute.get("p_fb_star")
    if not (
        isinstance(p_fb, (int, float)) and not isinstance(p_fb, bool)
        and isinstance(p_fb_star, (int, float)) and not isinstance(p_fb_star, bool)
    ):
        errors.append("p_fb and p_fb_star must be numeric")

    by_rule = escalations.get("by_rule")
    total = escalations.get("total")
    required_rules = (
        "ESC-ABSTAIN", "ESC-RESET", "ESC-NEAR-LIMIT",
        "ESC-BUDGET", "ESC-FAIL-BOUNDS",
    )
    if isinstance(by_rule, Mapping):
        if all(isinstance(by_rule.get(k), int) and not isinstance(by_rule.get(k), bool) for k in required_rules):
            if isinstance(total, int) and not isinstance(total, bool):
                if total != sum(by_rule[k] for k in required_rules):
                    errors.append("escalations.total must equal the sum of by_rule counts")
            else:
                errors.append("escalations.total must be an integer")
        else:
            errors.append("all required by_rule counts must be integers")
    else:
        errors.append("escalations.by_rule must be an object")

    shortlist = timing.get("time_to_first_shortlist_sec")
    wall = timing.get("wall_clock_sec")
    if shortlist is not None and isinstance(shortlist, (int, float)) and isinstance(wall, (int, float)):
        if shortlist > wall:
            errors.append("time_to_first_shortlist_sec cannot exceed wall_clock_sec")

    verified = quality.get("verified_pass_count")
    false_pass = quality.get("surrogate_false_pass_count")
    if not (
        isinstance(verified, int) and not isinstance(verified, bool)
        and isinstance(false_pass, int) and not isinstance(false_pass, bool)
    ):
        errors.append("quality counts must be integers")

    return errors
