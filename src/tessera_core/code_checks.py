"""Traceable structural design-check result contracts.

No resistance, stability, serviceability, or code-prescribed equations are
implemented here. A PASS is only as valid as the registered method and inputs
that produced the result.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
import re


_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")


class CodeCheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_EVALUATED = "NOT_EVALUATED"
    INDETERMINATE = "INDETERMINATE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


def _text(value: str, field: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field}_MUST_BE_TEXT")
    if not value.strip():
        raise ValueError(f"{field}_REQUIRED")


def _number(value: float, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field}_MUST_BE_NUMERIC")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{field}_MUST_BE_FINITE_NONNEGATIVE")


@dataclass(frozen=True)
class CodeCheckResult:
    """One provision-level demand/capacity result bound to exact inputs."""

    check_id: str
    provision: str
    limit_state: str
    status: CodeCheckStatus
    design_basis_fingerprint: str
    model_fingerprint: str
    method_id: str
    method_version: str
    explanation: str
    demand: float | None = None
    capacity: float | None = None
    utilization: float | None = None
    unit: str | None = None
    evidence_refs: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    def validate(self) -> None:
        for field in ("check_id", "provision", "limit_state", "method_id",
                      "method_version", "explanation"):
            _text(getattr(self, field), f"CHECK_{field.upper()}")
        if not isinstance(self.status, CodeCheckStatus):
            raise TypeError("CHECK_STATUS_INVALID")
        for field in ("design_basis_fingerprint", "model_fingerprint"):
            value = getattr(self, field)
            if not isinstance(value, str) or not _FINGERPRINT.fullmatch(value):
                raise ValueError(f"CHECK_{field.upper()}_INVALID")

        for field in ("evidence_refs", "assumptions", "limitations"):
            values = getattr(self, field)
            if not isinstance(values, tuple):
                raise TypeError(f"CHECK_{field.upper()}_MUST_BE_TUPLE")
            for item in values:
                _text(item, f"CHECK_{field.upper()}_ITEM")

        ratios = (self.demand, self.capacity, self.utilization)
        if self.status in {CodeCheckStatus.PASS, CodeCheckStatus.FAIL}:
            if any(value is None for value in ratios) or self.unit is None:
                raise ValueError("EVALUATED_CHECK_REQUIRES_RATIO_AND_UNIT")
            _number(self.demand, "CHECK_DEMAND")
            _number(self.capacity, "CHECK_CAPACITY")
            _number(self.utilization, "CHECK_UTILIZATION")
            if self.capacity == 0:
                raise ValueError("CHECK_CAPACITY_MUST_BE_POSITIVE")
            _text(self.unit, "CHECK_UNIT")
            expected = self.demand / self.capacity
            if not math.isclose(self.utilization, expected, rel_tol=1e-9, abs_tol=1e-12):
                raise ValueError("CHECK_UTILIZATION_INCONSISTENT")
            is_pass = self.utilization <= 1.0
            if (self.status == CodeCheckStatus.PASS) != is_pass:
                raise ValueError("CHECK_STATUS_INCONSISTENT_WITH_UTILIZATION")
        elif any(value is not None for value in ratios) or self.unit is not None:
            raise ValueError("UNEVALUATED_CHECK_CANNOT_CARRY_RATIO")
        if self.status in {CodeCheckStatus.INDETERMINATE, CodeCheckStatus.NOT_APPLICABLE}:
            _text(self.explanation, "CHECK_EXPLANATION")
