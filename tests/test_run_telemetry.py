from __future__ import annotations

import copy
import unittest

from tessera_core.run_telemetry import (
    fallback_economics_qualify,
    validate_run_telemetry,
)


VALID = {
    "run_id": "sweep-example",
    "timestamp_utc": "2026-12-10T11:46:00Z",
    "track": "office",
    "timing": {
        "wall_clock_sec": 410.0,
        "active_engineer_min": 18.5,
        "time_to_first_shortlist_sec": 295.0,
    },
    "compute": {
        "exact_runs_used": 64,
        "exact_runs_baseline": 300,
        "exact_runs_saved": 236,
        "exact_runs_saved_pct": 0.7867,
        "p_fb": 0.14,
        "p_fb_star": 0.25,
        "cache_hits": 28,
    },
    "escalations": {
        "total": 5,
        "by_rule": {
            "ESC-ABSTAIN": 0,
            "ESC-RESET": 1,
            "ESC-NEAR-LIMIT": 4,
            "ESC-BUDGET": 0,
            "ESC-FAIL-BOUNDS": 0,
        },
    },
    "quality_and_rework": {
        "verified_pass_count": 42,
        "surrogate_false_pass_count": 0,
        "rework_hours": 1.25,
    },
    "provenance_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
}


class RunTelemetryTests(unittest.TestCase):
    def test_valid_record_has_no_cross_field_errors(self) -> None:
        self.assertEqual(validate_run_telemetry(VALID), [])

    def test_exact_run_savings_are_derived_consistently(self) -> None:
        record = copy.deepcopy(VALID)
        record["compute"]["exact_runs_saved"] = 237
        self.assertTrue(any("exact_runs_saved must equal" in e for e in validate_run_telemetry(record)))

    def test_compute_regression_is_valid_telemetry(self) -> None:
        record = copy.deepcopy(VALID)
        record["compute"].update({
            "exact_runs_used": 320,
            "exact_runs_saved": -20,
            "exact_runs_saved_pct": -0.0667,
        })
        self.assertEqual(validate_run_telemetry(record), [])

    def test_saved_percentage_must_match(self) -> None:
        record = copy.deepcopy(VALID)
        record["compute"]["exact_runs_saved_pct"] = 0.70
        self.assertTrue(any("exact_runs_saved_pct" in e for e in validate_run_telemetry(record)))

    def test_fallback_break_even_is_strict_and_separate_from_record_validity(self) -> None:
        self.assertTrue(fallback_economics_qualify(0.14, 0.25))
        self.assertFalse(fallback_economics_qualify(0.25, 0.25))
        record = copy.deepcopy(VALID)
        record["compute"]["p_fb"] = record["compute"]["p_fb_star"]
        self.assertEqual(validate_run_telemetry(record), [])

    def test_escalation_total_must_equal_rule_sum(self) -> None:
        record = copy.deepcopy(VALID)
        record["escalations"]["total"] = 4
        self.assertTrue(any("escalations.total" in e for e in validate_run_telemetry(record)))

    def test_shortlist_time_cannot_exceed_wall_time(self) -> None:
        record = copy.deepcopy(VALID)
        record["timing"]["time_to_first_shortlist_sec"] = 411
        self.assertTrue(any("cannot exceed wall_clock_sec" in e for e in validate_run_telemetry(record)))

    def test_missing_nested_object_is_reported(self) -> None:
        record = copy.deepcopy(VALID)
        del record["compute"]
        self.assertTrue(validate_run_telemetry(record))


if __name__ == "__main__":
    unittest.main()
