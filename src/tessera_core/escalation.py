"""Deterministic structural escalation policy ESC-001 for Tessera.

This module owns engineering-domain escalation rules. CAL remains responsible
for generic evidence/event integrity; it does not import this module.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import hashlib
import json
import math
from types import MappingProxyType
from typing import Any, Mapping


class Disposition(StrEnum):
    ABSTAIN = "ABSTAIN"
    GHRS_RESET = "GHRS_RESET"
    FAIL_BOUNDS = "FAIL_BOUNDS"
    PASS = "PASS"


class Severity(StrEnum):
    INFO = "INFO"
    SOFT_HOLD = "SOFT_HOLD"
    HARD_STOP = "HARD_STOP"


class WorkflowAction(StrEnum):
    CONTINUE = "CONTINUE"
    REQUIRE_ENGINEER_REVIEW = "REQUIRE_ENGINEER_REVIEW"
    HALT_CANDIDATE = "HALT_CANDIDATE"
    HALT_BATCH = "HALT_BATCH"
    PAUSE_AND_REANCHOR = "PAUSE_AND_REANCHOR"
    DISABLE_SURROGATE = "DISABLE_SURROGATE"
    SWITCH_TO_EXACT_ONLY = "SWITCH_TO_EXACT_ONLY"
    EXPORT_PARTIAL_RESULTS = "EXPORT_PARTIAL_RESULTS"


@dataclass(frozen=True, slots=True)
class EscalationPolicy:
    """Immutable policy thresholds; the manifest digest binds every decision."""

    version: str = "1.0.0"
    reset_count_limit: int = 3
    reset_rate_limit: float = 0.15
    near_limit_ratio: float = 0.90
    low_sensitivity_near_limit_ratio: float = 0.95
    drift_near_limit_ratio: float = 0.85
    minimum_fallback_warmup_candidates: int = 25

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("policy version must be non-empty")
        if isinstance(self.reset_count_limit, bool) or not isinstance(self.reset_count_limit, int) or self.reset_count_limit < 1:
            raise ValueError("reset_count_limit must be a positive integer")
        if isinstance(self.minimum_fallback_warmup_candidates, bool) or not isinstance(self.minimum_fallback_warmup_candidates, int) or self.minimum_fallback_warmup_candidates < 1:
            raise ValueError("minimum_fallback_warmup_candidates must be a positive integer")
        for name in (
            "reset_rate_limit", "near_limit_ratio",
            "low_sensitivity_near_limit_ratio", "drift_near_limit_ratio",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
            if not 0.0 < value <= 1.0:
                raise ValueError(f"{name} must be in (0, 1]")
        if self.low_sensitivity_near_limit_ratio < self.near_limit_ratio:
            raise ValueError("low-sensitivity threshold cannot be stricter than general threshold")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "TESSERA-ENGINEERING-ESCALATION-POLICY-ESC-001",
            "version": self.version,
            "reset_count_limit": self.reset_count_limit,
            "reset_rate_limit": self.reset_rate_limit,
            "reset_rate_window": "current_run",
            "near_limit_ratio": self.near_limit_ratio,
            "low_sensitivity_near_limit_ratio": self.low_sensitivity_near_limit_ratio,
            "drift_near_limit_ratio": self.drift_near_limit_ratio,
            "minimum_fallback_warmup_candidates": self.minimum_fallback_warmup_candidates,
            "fallback_rate_policy": "p_fb >= p_fb_star switches to exact-only and requires review",
            "budget_policy": "hard cap when exact_solver_calls >= allocated_calls or runtime_seconds >= allocated_runtime_seconds",
            "disposition_precedence": ["ABSTAIN", "GHRS_RESET", "FAIL_BOUNDS", "PASS"],
            "limitations": [
                "Thresholds are policy defaults and require project/design-basis approval before engineering use",
                "Near-limit thresholds are escalation triggers, not code acceptance criteria",
                "Fallback rate is a computational routing metric, not a structural failure probability",
                "This policy does not perform structural analysis, design-code checks, or professional approval",
            ],
        }

    @property
    def manifest_sha256(self) -> str:
        payload = json.dumps(
            self.to_dict(), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True, slots=True)
class EscalationContext:
    """Facts supplied by deterministic evaluators; no hidden model inference."""

    run_id: str
    candidate_id: str | None
    sequence: int
    input_sha256: str
    disposition: Disposition
    evidence_sha256: str | None = None
    candidate_manifest_sha256: str | None = None
    abstain_reasons: tuple[str, ...] = ()
    ghrs_reset: bool = False
    cumulative_resets: int = 0
    evaluated_steps: int = 0
    utilization_ratios: Mapping[str, float] = field(default_factory=dict)
    low_sensitivity_checks: frozenset[str] = frozenset()
    drift_ratio: float | None = None
    sharp_demand_jump: bool = False
    p_fb: float | None = None
    p_fb_star: float | None = None
    evaluated_candidates: int = 0
    exact_solver_calls: int = 0
    exact_solver_call_budget: int | None = None
    runtime_seconds: float = 0.0
    runtime_budget_seconds: float | None = None
    is_baseline_or_incumbent: bool = False
    sweep_complete: bool = False
    exact_pass_candidates: int | None = None

    def __post_init__(self) -> None:
        for name in ("run_id", "input_sha256"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if len(self.input_sha256) != 64 or any(c not in "0123456789abcdef" for c in self.input_sha256):
            raise ValueError("input_sha256 must be a lowercase SHA-256 digest")
        if self.candidate_id is not None and (not isinstance(self.candidate_id, str) or not self.candidate_id.strip()):
            raise ValueError("candidate_id must be non-empty when supplied")
        for name in ("evidence_sha256", "candidate_manifest_sha256"):
            digest = getattr(self, name)
            if digest is not None and (not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
                raise ValueError(f"{name} must be a lowercase SHA-256 digest when supplied")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        if not isinstance(self.disposition, Disposition):
            raise TypeError("disposition must be a Disposition")
        for name in ("cumulative_resets", "evaluated_steps", "evaluated_candidates", "exact_solver_calls"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.exact_pass_candidates is not None and (
            isinstance(self.exact_pass_candidates, bool)
            or not isinstance(self.exact_pass_candidates, int)
            or self.exact_pass_candidates < 0
        ):
            raise ValueError("exact_pass_candidates must be a non-negative integer")
        _finite_optional(self.drift_ratio, "drift_ratio")
        _finite_optional(self.p_fb, "p_fb")
        _finite_optional(self.p_fb_star, "p_fb_star")
        _finite_optional(self.runtime_seconds, "runtime_seconds")
        _finite_optional(self.exact_solver_call_budget, "exact_solver_call_budget")
        _finite_optional(self.runtime_budget_seconds, "runtime_budget_seconds")
        if self.exact_solver_call_budget is not None and (isinstance(self.exact_solver_call_budget, bool) or not isinstance(self.exact_solver_call_budget, int) or self.exact_solver_call_budget < 1):
            raise ValueError("exact_solver_call_budget must be a positive integer")
        if self.runtime_budget_seconds is not None and self.runtime_budget_seconds <= 0:
            raise ValueError("runtime_budget_seconds must be positive")
        if self.drift_ratio is not None and self.drift_ratio < 0:
            raise ValueError("drift_ratio cannot be negative")
        if self.runtime_seconds < 0:
            raise ValueError("runtime_seconds cannot be negative")
        for key, value in self.utilization_ratios.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("utilization ratio keys must be non-empty strings")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"utilization ratio {key} must be finite and non-negative")
        object.__setattr__(self, "utilization_ratios", MappingProxyType(dict(self.utilization_ratios)))
        object.__setattr__(self, "low_sensitivity_checks", frozenset(self.low_sensitivity_checks))
        object.__setattr__(self, "abstain_reasons", tuple(self.abstain_reasons))
        if self.p_fb is not None and not 0 <= self.p_fb <= 1:
            raise ValueError("p_fb must be in [0, 1]")
        if self.p_fb_star is not None and not 0 <= self.p_fb_star <= 1:
            raise ValueError("p_fb_star must be in [0, 1]")


def _finite_optional(value: float | int | None, name: str) -> None:
    if value is not None and (
        isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
    ):
        raise ValueError(f"{name} must be finite when supplied")


@dataclass(frozen=True, slots=True)
class EscalationDecision:
    rule_id: str
    severity: Severity
    workflow_action: WorkflowAction
    required_action: str
    metrics: Mapping[str, Any]
    disposition: Disposition
    run_id: str
    candidate_id: str | None
    sequence: int
    input_sha256: str
    policy_version: str
    policy_manifest_sha256: str
    evidence_sha256: str | None
    candidate_manifest_sha256: str | None

    def to_event_dict(self) -> dict[str, Any]:
        """Return a payload compatible with CAL's generic escalation event fields."""
        return {
            "schema_version": "1.0",
            "run_id": self.run_id,
            "event_id": f"{self.run_id}:{self.sequence}:{self.rule_id}",
            "sequence": self.sequence,
            "candidate_id": self.candidate_id,
            "rule_id": self.rule_id,
            "policy_version": self.policy_version,
            "disposition": self.disposition.value,
            "severity": self.severity.value,
            "workflow_action": self.workflow_action.value,
            "metrics": dict(self.metrics),
            "input_sha256": self.input_sha256,
            "candidate_manifest_sha256": self.candidate_manifest_sha256,
            "policy_manifest_sha256": self.policy_manifest_sha256,
            "evidence_sha256": self.evidence_sha256,
            "required_action": self.required_action,
            "human_review": {
                "status": "PENDING" if self.severity != Severity.INFO else "NOT_REQUIRED",
                "reviewer_id": None,
                "reviewed_at": None,
            },
        }


class EngineeringEscalationEngine:
    """Evaluate ESC-001 rules in deterministic precedence order."""

    _ORDER = {
        "ESC-ABSTAIN": 0,
        "ESC-RESET": 1,
        "ESC-FAIL-BOUNDS": 2,
        "ESC-BUDGET": 3,
        "ESC-NEAR-LIMIT": 4,
    }

    def __init__(self, policy: EscalationPolicy | None = None) -> None:
        self.policy = policy or EscalationPolicy()

    def evaluate(self, context: EscalationContext) -> tuple[EscalationDecision, ...]:
        if not isinstance(context, EscalationContext):
            raise TypeError("context must be an EscalationContext")
        events: list[EscalationDecision] = []

        def emit(rule_id: str, severity: Severity, action: WorkflowAction,
                 required: str, metrics: Mapping[str, Any]) -> None:
            events.append(EscalationDecision(
                rule_id=rule_id, severity=severity, workflow_action=action,
                required_action=required, metrics=dict(metrics),
                disposition=context.disposition, run_id=context.run_id,
                candidate_id=context.candidate_id, sequence=context.sequence,
                input_sha256=context.input_sha256,
                policy_version=self.policy.version,
                policy_manifest_sha256=self.policy.manifest_sha256,
                evidence_sha256=context.evidence_sha256,
                candidate_manifest_sha256=context.candidate_manifest_sha256,
            ))

        # 1. ABSTAIN always has highest precedence.
        if context.disposition == Disposition.ABSTAIN or context.abstain_reasons:
            emit(
                "ESC-ABSTAIN", Severity.HARD_STOP, WorkflowAction.HALT_CANDIDATE,
                "Inspect missing witnesses, geometry/datum inputs, or solver convergence; correct and authorize a fresh run.",
                {"abstain_reasons": list(context.abstain_reasons)},
            )
            return tuple(events)

        # 2. Reset escalation precedes FAIL_BOUNDS and PASS.
        reset_rate = (
            context.cumulative_resets / context.evaluated_steps
            if context.evaluated_steps > 0 else 0.0
        )
        repeated_reset = (
            context.cumulative_resets >= self.policy.reset_count_limit
            or reset_rate >= self.policy.reset_rate_limit
        )
        if context.ghrs_reset or context.disposition == Disposition.GHRS_RESET:
            if repeated_reset:
                emit(
                    "ESC-RESET", Severity.HARD_STOP, WorkflowAction.DISABLE_SURROGATE,
                    "Disable surrogate screening for this run; inspect step size, domain coverage and nonlinear/buckling sensitivity before resuming.",
                    {"cumulative_resets": context.cumulative_resets,
                     "evaluated_steps": context.evaluated_steps, "reset_rate": reset_rate},
                )
            else:
                emit(
                    "ESC-RESET", Severity.SOFT_HOLD, WorkflowAction.PAUSE_AND_REANCHOR,
                    "Re-anchor on the exact reference state; review the isolated reset before automatic candidate selection.",
                    {"cumulative_resets": context.cumulative_resets,
                     "evaluated_steps": context.evaluated_steps, "reset_rate": reset_rate},
                )
        elif repeated_reset:
            emit(
                "ESC-RESET", Severity.HARD_STOP, WorkflowAction.DISABLE_SURROGATE,
                "Disable surrogate screening for this run; inspect reset accumulation before resuming.",
                {"cumulative_resets": context.cumulative_resets,
                 "evaluated_steps": context.evaluated_steps, "reset_rate": reset_rate},
            )

        # 3. FAIL_BOUNDS only escalates campaign-critical failures.
        if context.disposition == Disposition.FAIL_BOUNDS and context.is_baseline_or_incumbent:
            emit(
                "ESC-FAIL-BOUNDS", Severity.HARD_STOP, WorkflowAction.HALT_BATCH,
                "Re-assess member sizing, structural-system stiffness, and load/capacity assumptions.",
                {"baseline_or_incumbent": True},
            )
        if context.sweep_complete and context.exact_pass_candidates == 0:
            emit(
                "ESC-FAIL-BOUNDS", Severity.HARD_STOP, WorkflowAction.HALT_BATCH,
                "Review governing limit states, load cases and member demands; no exact-reference PASS candidate was found.",
                {"sweep_complete": True, "exact_pass_candidates": 0},
            )

        # 4. Budget policy: fallback routing after warm-up; hard cap stops the batch.
        fallback_trigger = (
            context.evaluated_candidates >= self.policy.minimum_fallback_warmup_candidates
            and context.p_fb is not None and context.p_fb_star is not None
            and context.p_fb >= context.p_fb_star
        )
        call_cap = (
            context.exact_solver_call_budget is not None
            and context.exact_solver_calls >= context.exact_solver_call_budget
        )
        runtime_cap = (
            context.runtime_budget_seconds is not None
            and context.runtime_seconds >= context.runtime_budget_seconds
        )
        if call_cap or runtime_cap:
            emit(
                "ESC-BUDGET", Severity.HARD_STOP, WorkflowAction.EXPORT_PARTIAL_RESULTS,
                "Pause the sweep and export verified results to date; request an explicit budget decision before continuing.",
                {"exact_solver_calls": context.exact_solver_calls,
                 "exact_solver_call_budget": context.exact_solver_call_budget,
                 "runtime_seconds": context.runtime_seconds,
                 "runtime_budget_seconds": context.runtime_budget_seconds,
                 "p_fb": context.p_fb, "p_fb_star": context.p_fb_star},
            )
        elif fallback_trigger:
            emit(
                "ESC-BUDGET", Severity.SOFT_HOLD, WorkflowAction.SWITCH_TO_EXACT_ONLY,
                "Switch to exact-only or capped evaluation; review fallback economics and search bounds.",
                {"p_fb": context.p_fb, "p_fb_star": context.p_fb_star,
                 "evaluated_candidates": context.evaluated_candidates},
            )

        # 5. Near-limit is evaluated last and never overrides a higher condition.
        near_checks = {}
        for check_id, ratio in context.utilization_ratios.items():
            threshold = (
                self.policy.low_sensitivity_near_limit_ratio
                if check_id in context.low_sensitivity_checks
                else self.policy.near_limit_ratio
            )
            if ratio >= threshold:
                near_checks[check_id] = {"ratio": ratio, "threshold": threshold}
        drift_near = (
            context.drift_ratio is not None
            and context.drift_ratio >= self.policy.drift_near_limit_ratio
        )
        if near_checks or drift_near or context.sharp_demand_jump:
            emit(
                "ESC-NEAR-LIMIT", Severity.SOFT_HOLD, WorkflowAction.REQUIRE_ENGINEER_REVIEW,
                "Force exact reference evaluation; engineer to review governing margins, load combinations, detailing and tolerance sensitivity before shortlist sign-off.",
                {"near_limit_checks": near_checks, "drift_ratio": context.drift_ratio,
                 "drift_threshold": self.policy.drift_near_limit_ratio,
                 "sharp_demand_jump": context.sharp_demand_jump,
                 "force_exact_reference_evaluation": True,
                 "block_automatic_selection": True},
            )

        return tuple(sorted(events, key=lambda item: self._ORDER[item.rule_id]))

    @staticmethod
    def aggregate_action(decisions: tuple[EscalationDecision, ...]) -> WorkflowAction:
        """Return the most restrictive action; caller must enforce candidate/batch scope."""
        if not decisions:
            return WorkflowAction.CONTINUE
        if any(item.severity == Severity.HARD_STOP for item in decisions):
            hard = [item for item in decisions if item.severity == Severity.HARD_STOP]
            if any(item.workflow_action == WorkflowAction.DISABLE_SURROGATE for item in hard):
                return WorkflowAction.DISABLE_SURROGATE
            if any(item.workflow_action == WorkflowAction.EXPORT_PARTIAL_RESULTS for item in hard):
                return WorkflowAction.EXPORT_PARTIAL_RESULTS
            if any(item.workflow_action == WorkflowAction.HALT_BATCH for item in hard):
                return WorkflowAction.HALT_BATCH
            return WorkflowAction.HALT_CANDIDATE
        if any(item.workflow_action == WorkflowAction.SWITCH_TO_EXACT_ONLY for item in decisions):
            return WorkflowAction.SWITCH_TO_EXACT_ONLY
        if any(item.workflow_action == WorkflowAction.PAUSE_AND_REANCHOR for item in decisions):
            return WorkflowAction.PAUSE_AND_REANCHOR
        if any(item.severity == Severity.SOFT_HOLD for item in decisions):
            return WorkflowAction.REQUIRE_ENGINEER_REVIEW
        return WorkflowAction.CONTINUE
