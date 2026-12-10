"""Surrogate qualification gates for structural candidate screening.

Metrics are computed by a benchmark runner against exact reference outputs.
This module validates the reported benchmark and decides whether the model may
be used as a conservative pre-screener. It never replaces exact verification.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


class QualificationStatus(str, Enum):
    ABSTAIN = "ABSTAIN"
    FAIL = "FAIL"
    PASS = "PASS"


@dataclass(frozen=True)
class SurrogateBenchmarkMetrics:
    """Held-out benchmark metrics; rates are fractions in [0, 1]."""

    sample_count: int
    boundary_sample_count: int
    derivative_sample_count: int
    ood_cases_included: bool
    screening_margin_validated: bool
    boundary_max_abs_error: float | None
    boundary_false_accept_rate: float | None
    boundary_false_reject_rate: float | None
    derivative_max_relative_error: float | None
    spearman_min: float | None
    kendall_min: float | None
    pareto_recall: float | None
    false_pareto_rate: float | None
    hypervolume_gap: float | None
    fallback_rate: float | None
    break_even_fallback_rate: float | None
    horizon_reset_rate: float | None
    abstain_rate: float | None
    exact_solver_savings_ratio: float | None

    def validate(self) -> None:
        if self.sample_count <= 0:
            raise ValueError("BENCHMARK_SAMPLE_COUNT_REQUIRED")
        if self.boundary_sample_count <= 0:
            raise ValueError("BOUNDARY_SAMPLE_COUNT_REQUIRED")
        if self.derivative_sample_count <= 0:
            raise ValueError("DERIVATIVE_SAMPLE_COUNT_REQUIRED")
        if not isinstance(self.ood_cases_included, bool):
            raise TypeError("OOD_FLAG_MUST_BE_BOOLEAN")
        if not isinstance(self.screening_margin_validated, bool):
            raise TypeError("SCREENING_MARGIN_FLAG_MUST_BE_BOOLEAN")

        rate_fields = (
            "boundary_false_accept_rate",
            "boundary_false_reject_rate",
            "pareto_recall",
            "false_pareto_rate",
            "fallback_rate",
            "break_even_fallback_rate",
            "horizon_reset_rate",
            "abstain_rate",
        )
        for name in rate_fields:
            value = getattr(self, name)
            if value is not None and (
                not math.isfinite(value) or value < 0.0 or value > 1.0
            ):
                raise ValueError(f"{name.upper()}_OUT_OF_RANGE")

        bounded_fields = ("spearman_min", "kendall_min")
        for name in bounded_fields:
            value = getattr(self, name)
            if value is not None and (
                not math.isfinite(value) or value < -1.0 or value > 1.0
            ):
                raise ValueError(f"{name.upper()}_OUT_OF_RANGE")

        nonnegative_fields = (
            "boundary_max_abs_error",
            "derivative_max_relative_error",
            "hypervolume_gap",
        )
        for name in nonnegative_fields:
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or value < 0.0):
                raise ValueError(f"{name.upper()}_INVALID")

        value = self.exact_solver_savings_ratio
        if value is not None and (not math.isfinite(value) or value > 1.0):
            raise ValueError("EXACT_SOLVER_SAVINGS_RATIO_INVALID")


@dataclass(frozen=True)
class SurrogateQualificationThresholds:
    """Project-declared acceptance limits; no universal defaults are implied."""

    boundary_max_abs_error: float
    boundary_false_accept_rate_max: float
    boundary_false_reject_rate_max: float
    derivative_max_relative_error: float
    spearman_min: float
    kendall_min: float
    pareto_recall_min: float
    false_pareto_rate_max: float
    hypervolume_gap_max: float
    horizon_reset_rate_max: float
    abstain_rate_max: float
    exact_solver_savings_ratio_min: float

    def validate(self) -> None:
        for name, value in self.__dict__.items():
            if not math.isfinite(value):
                raise ValueError(f"{name.upper()}_MUST_BE_FINITE")
        for name in (
            "boundary_max_abs_error",
            "boundary_false_accept_rate_max",
            "boundary_false_reject_rate_max",
            "derivative_max_relative_error",
            "false_pareto_rate_max",
            "hypervolume_gap_max",
            "horizon_reset_rate_max",
            "abstain_rate_max",
        ):
            if getattr(self, name) < 0.0:
                raise ValueError(f"{name.upper()}_MUST_BE_NONNEGATIVE")
        for name in (
            "boundary_false_accept_rate_max",
            "boundary_false_reject_rate_max",
            "pareto_recall_min",
            "false_pareto_rate_max",
            "horizon_reset_rate_max",
            "abstain_rate_max",
            "exact_solver_savings_ratio_min",
        ):
            if getattr(self, name) > 1.0:
                raise ValueError(f"{name.upper()}_MUST_NOT_EXCEED_ONE")
        for name in ("spearman_min", "kendall_min"):
            if getattr(self, name) < -1.0 or getattr(self, name) > 1.0:
                raise ValueError(f"{name.upper()}_OUT_OF_RANGE")


@dataclass(frozen=True)
class SurrogateQualification:
    status: QualificationStatus
    failed_criteria: tuple[str, ...]
    missing_criteria: tuple[str, ...]


def qualify_surrogate(
    metrics: SurrogateBenchmarkMetrics,
    thresholds: SurrogateQualificationThresholds,
) -> SurrogateQualification:
    """Apply fail-closed qualification to a held-out exact-reference benchmark.

    Missing metrics or missing boundary/OOD coverage abstain. Measured
    criterion violations fail. A PASS is permission for conservative
    pre-screening only, never for final candidate acceptance.
    """
    metrics.validate()
    thresholds.validate()

    required = (
        "boundary_max_abs_error",
        "boundary_false_accept_rate",
        "boundary_false_reject_rate",
        "derivative_max_relative_error",
        "spearman_min",
        "kendall_min",
        "pareto_recall",
        "false_pareto_rate",
        "hypervolume_gap",
        "fallback_rate",
        "break_even_fallback_rate",
        "horizon_reset_rate",
        "abstain_rate",
        "exact_solver_savings_ratio",
    )
    missing = tuple(name for name in required if getattr(metrics, name) is None)
    if not metrics.ood_cases_included:
        missing += ("ood_cases_included",)
    if not metrics.screening_margin_validated:
        missing += ("screening_margin_validated",)

    checks = (
        ("boundary_max_abs_error", metrics.boundary_max_abs_error, "<=", thresholds.boundary_max_abs_error),
        ("boundary_false_accept_rate", metrics.boundary_false_accept_rate, "<=", thresholds.boundary_false_accept_rate_max),
        ("boundary_false_reject_rate", metrics.boundary_false_reject_rate, "<=", thresholds.boundary_false_reject_rate_max),
        ("derivative_max_relative_error", metrics.derivative_max_relative_error, "<=", thresholds.derivative_max_relative_error),
        ("spearman_min", metrics.spearman_min, ">=", thresholds.spearman_min),
        ("kendall_min", metrics.kendall_min, ">=", thresholds.kendall_min),
        ("pareto_recall", metrics.pareto_recall, ">=", thresholds.pareto_recall_min),
        ("false_pareto_rate", metrics.false_pareto_rate, "<=", thresholds.false_pareto_rate_max),
        ("hypervolume_gap", metrics.hypervolume_gap, "<=", thresholds.hypervolume_gap_max),
        ("horizon_reset_rate", metrics.horizon_reset_rate, "<=", thresholds.horizon_reset_rate_max),
        ("abstain_rate", metrics.abstain_rate, "<=", thresholds.abstain_rate_max),
        ("exact_solver_savings_ratio", metrics.exact_solver_savings_ratio, ">=", thresholds.exact_solver_savings_ratio_min),
    )
    failed = []
    for name, value, operator, limit in checks:
        if value is None:
            continue
        if (operator == "<=" and value > limit) or (operator == ">=" and value < limit):
            failed.append(name)

    # The economic condition is strict: equality is not a break-even win.
    if (
        metrics.fallback_rate is not None
        and metrics.break_even_fallback_rate is not None
        and metrics.fallback_rate >= metrics.break_even_fallback_rate
    ):
        failed.append("fallback_rate_below_break_even")

    if failed:
        status = QualificationStatus.FAIL
    elif missing:
        status = QualificationStatus.ABSTAIN
    else:
        status = QualificationStatus.PASS
    return SurrogateQualification(status, tuple(failed), missing)
