from __future__ import annotations

import json
from pathlib import Path

import pytest

from tessera_core.escalation import (
    Disposition,
    EngineeringEscalationEngine,
    EscalationContext,
    EscalationPolicy,
    Severity,
    WorkflowAction,
)


def ctx(**overrides):
    values = {
        "run_id": "run-001",
        "candidate_id": "FFD-042",
        "sequence": 42,
        "input_sha256": "a" * 64,
        "disposition": Disposition.PASS,
    }
    values.update(overrides)
    return EscalationContext(**values)


def test_policy_manifest_is_stable_and_threshold_bound():
    p1 = EscalationPolicy()
    p2 = EscalationPolicy()
    changed = EscalationPolicy(near_limit_ratio=0.91)
    assert p1.manifest_sha256 == p2.manifest_sha256
    assert p1.manifest_sha256 != changed.manifest_sha256
    manifest_path = Path(__file__).parents[1] / "tessera_adapters" / "engineering_escalation_policy_esc_001.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    import hashlib
    assert hashlib.sha256(canonical).hexdigest() == p1.manifest_sha256


def test_abstain_overrides_reset_fail_and_near_limit():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(
        disposition=Disposition.ABSTAIN,
        ghrs_reset=True,
        cumulative_resets=3,
        evaluated_steps=10,
        utilization_ratios={"ULS": 1.2},
        abstain_reasons=("missing_witness",),
    ))
    assert [d.rule_id for d in decisions] == ["ESC-ABSTAIN"]
    assert decisions[0].severity == Severity.HARD_STOP
    assert engine.aggregate_action(decisions) == WorkflowAction.HALT_CANDIDATE


def test_single_reset_is_soft_hold_and_reanchors():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(
        disposition=Disposition.GHRS_RESET, ghrs_reset=True,
        cumulative_resets=1, evaluated_steps=10,
    ))
    assert decisions[0].rule_id == "ESC-RESET"
    assert decisions[0].severity == Severity.SOFT_HOLD
    assert engine.aggregate_action(decisions) == WorkflowAction.PAUSE_AND_REANCHOR


@pytest.mark.parametrize(
    ("resets", "steps"),
    [(3, 30), (2, 10)],
)
def test_reset_disposition_triggers_without_separate_boolean_flag():
    decisions = EngineeringEscalationEngine().evaluate(ctx(
        disposition=Disposition.GHRS_RESET, cumulative_resets=1, evaluated_steps=10,
    ))
    assert decisions[0].rule_id == "ESC-RESET"


def test_repeat_reset_count_or_rate_disables_surrogate(resets, steps):
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(
        ghrs_reset=True, cumulative_resets=resets, evaluated_steps=steps,
    ))
    assert decisions[0].severity == Severity.HARD_STOP
    assert decisions[0].workflow_action == WorkflowAction.DISABLE_SURROGATE


def test_near_limit_general_and_low_sensitivity_thresholds():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(utilization_ratios={
        "ULS_AXIAL": 0.90, "SLS_MINOR": 0.949,
    }, low_sensitivity_checks=frozenset({"SLS_MINOR"})))
    assert len(decisions) == 1
    assert decisions[0].rule_id == "ESC-NEAR-LIMIT"
    assert decisions[0].metrics["near_limit_checks"] == {
        "ULS_AXIAL": {"ratio": 0.90, "threshold": 0.90}
    }


def test_drift_and_demand_jump_trigger_review_even_with_pass():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(drift_ratio=0.85, sharp_demand_jump=True))
    assert decisions[0].severity == Severity.SOFT_HOLD
    assert decisions[0].workflow_action == WorkflowAction.REQUIRE_ENGINEER_REVIEW


def test_fallback_rate_waits_for_warmup_and_then_switches_exact_only():
    engine = EngineeringEscalationEngine()
    before = engine.evaluate(ctx(p_fb=0.40, p_fb_star=0.25, evaluated_candidates=24))
    after = engine.evaluate(ctx(p_fb=0.40, p_fb_star=0.25, evaluated_candidates=25))
    assert before == ()
    assert after[0].rule_id == "ESC-BUDGET"
    assert after[0].workflow_action == WorkflowAction.SWITCH_TO_EXACT_ONLY


def test_hard_budget_cap_exports_partial_verified_results():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(exact_solver_calls=10, exact_solver_call_budget=10))
    assert decisions[0].severity == Severity.HARD_STOP
    assert decisions[0].workflow_action == WorkflowAction.EXPORT_PARTIAL_RESULTS


def test_ordinary_candidate_fail_does_not_halt_whole_sweep():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(disposition=Disposition.FAIL_BOUNDS))
    assert decisions == ()


def test_incomplete_sweep_with_zero_pass_is_not_declared_infeasible():
    decisions = EngineeringEscalationEngine().evaluate(ctx(
        sweep_complete=False, exact_pass_candidates=0,
    ))
    assert not any(d.rule_id == "ESC-FAIL-BOUNDS" for d in decisions)


def test_reset_accumulation_escalates_even_when_current_candidate_passes():
    decisions = EngineeringEscalationEngine().evaluate(ctx(
        cumulative_resets=3, evaluated_steps=40,
    ))
    assert decisions[0].rule_id == "ESC-RESET"
    assert decisions[0].severity == Severity.HARD_STOP


def test_baseline_fail_and_completed_zero_pass_are_campaign_hard_stops():
    engine = EngineeringEscalationEngine()
    baseline = engine.evaluate(ctx(
        disposition=Disposition.FAIL_BOUNDS, is_baseline_or_incumbent=True,
    ))
    zero_pass = engine.evaluate(ctx(sweep_complete=True, exact_pass_candidates=0))
    assert any(d.rule_id == "ESC-FAIL-BOUNDS" for d in baseline)
    assert any(d.rule_id == "ESC-FAIL-BOUNDS" for d in zero_pass)
    assert engine.aggregate_action(baseline) == WorkflowAction.HALT_BATCH


def test_reset_precedes_fail_bounds_and_near_limit_in_event_order():
    engine = EngineeringEscalationEngine()
    decisions = engine.evaluate(ctx(
        disposition=Disposition.FAIL_BOUNDS,
        ghrs_reset=True, cumulative_resets=1, evaluated_steps=20,
        utilization_ratios={"ULS": 0.95},
    ))
    assert [d.rule_id for d in decisions] == ["ESC-RESET", "ESC-NEAR-LIMIT"]


def test_candidate_manifest_digest_is_forwarded_to_cal_event():
    digest = "c" * 64
    decision = EngineeringEscalationEngine().evaluate(ctx(
        candidate_manifest_sha256=digest,
        utilization_ratios={"ULS": 0.95},
    ))[0]
    assert decision.to_event_dict()["candidate_manifest_sha256"] == digest


def test_event_payload_is_compatible_with_cal_generic_event_shape():
    decision = EngineeringEscalationEngine().evaluate(ctx(
        utilization_ratios={"SLS_DRIFT": 0.94},
        evidence_sha256="b" * 64,
    ))[0]
    payload = decision.to_event_dict()
    assert payload["rule_id"] == "ESC-NEAR-LIMIT"
    assert payload["policy_manifest_sha256"] == decision.policy_manifest_sha256
    assert payload["input_sha256"] == "a" * 64
    assert payload["evidence_sha256"] == "b" * 64
    assert payload["human_review"]["status"] == "PENDING"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_rejects_non_finite_ratios(value):
    with pytest.raises(ValueError):
        ctx(utilization_ratios={"ULS": value})


def test_invalid_threshold_configuration_rejected():
    with pytest.raises(ValueError):
        EscalationPolicy(near_limit_ratio=1.1)
