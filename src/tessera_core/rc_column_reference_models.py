"""Typed clause-level results and deterministic aggregation for CC-001.

This module is a verification-result contract, not an ACI 318 calculation
engine. Clause mechanics and applicability must be sourced and reviewed
before a result can support a code-compliance claim.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


SIUnit = Literal[
    "1", "mm", "m", "mm2", "mm3", "mm4", "N", "kN", "MPa",
    "Nmm", "kNm", "rad", "microstrain",
]


class Quantity(StrictModel):
    """Finite scalar with an explicit, canonical SI unit label."""

    value: float = Field(allow_inf_nan=False)
    unit: SIUnit


class ClauseCheckResult(StrictModel):
    """One clause-level observation with explicit evidence qualification.

    ratio_definition controls interpretation:
      DEMAND_OVER_CAPACITY: ratio = demand / capacity.
      REQUIRED_OVER_ACTUAL: ratio = required / actual.
    In both cases margin = 1 - ratio, so positive margin is on the
    satisfying side of the limit. The producing check must document its
    source and applicability in evidence/provenance outside this model.
    """

    clause_id: str = Field(min_length=1)
    category: Literal[
        "PRECHECK", "SLENDERNESS", "AXIAL_CAP", "BIAXIAL_PM", "SHEAR", "DETAILING"
    ]
    axis: Literal["X", "Y", "BOTH", "XY"] | None = None
    load_combo_id: str | None = Field(default=None, min_length=1)
    required: bool
    status: Literal["PASS", "FAIL", "ABSTAIN", "NOT_APPLICABLE"]
    verification_status: Literal[
        "VERIFIED", "INDEPENDENTLY_REPRODUCED", "NOT_VERIFIED"
    ]
    reason_code: str | None = Field(default=None, min_length=1)
    applicability_reason: str | None = None
    metric_name: str | None = Field(default=None, min_length=1)
    demand: Quantity | None = None
    capacity: Quantity | None = None
    ratio_definition: Literal["DEMAND_OVER_CAPACITY", "REQUIRED_OVER_ACTUAL"] | None = None
    ratio: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    margin: float | None = Field(default=None, allow_inf_nan=False)
    source_record_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_result(self):
        if self.status == "NOT_APPLICABLE" and not self.applicability_reason:
            raise ValueError("NOT_APPLICABLE_REQUIRES_APPLICABILITY_REASON")

        if self.status == "ABSTAIN" and not self.reason_code:
            raise ValueError("ABSTAIN_REQUIRES_REASON_CODE")

        # PRECHECK rows may be binary evidence-presence/schema checks rather
        # than demand-capacity comparisons. Their metric_name identifies the
        # predicate; they intentionally carry no fabricated numerical ratio.
        if self.status in {"PASS", "FAIL"} and self.ratio is None and self.category != "PRECHECK":
            raise ValueError("PASS_FAIL_REQUIRE_COMPARABLE_RATIO_AND_MARGIN")
        if self.status == "FAIL" and self.category == "PRECHECK" and not self.reason_code:
            raise ValueError("PRECHECK_FAILURE_REQUIRES_REASON_CODE")

        if self.ratio is None:
            if self.margin is not None or self.ratio_definition is not None:
                raise ValueError("RATIO_AND_MARGIN_MUST_BE_SUPPLIED_TOGETHER")
        else:
            if self.margin is None or self.ratio_definition is None:
                raise ValueError("RATIO_REQUIRES_MARGIN_AND_DEFINITION")
            expected = 1.0 - self.ratio
            if abs(self.margin - expected) > 1e-12:
                raise ValueError("MARGIN_RATIO_INCONSISTENT")
            if self.status == "PASS" and self.margin < -1e-12:
                raise ValueError("PASS_REQUIRES_NONNEGATIVE_MARGIN")
            if self.status == "FAIL" and self.margin >= -1e-12:
                raise ValueError("FAIL_REQUIRES_NEGATIVE_MARGIN")

        if self.demand is not None and self.capacity is not None:
            if self.demand.unit != self.capacity.unit:
                raise ValueError("DEMAND_CAPACITY_UNIT_MISMATCH")
            if self.capacity.value <= 0:
                raise ValueError("CAPACITY_MUST_BE_POSITIVE")

        return self


class ClauseVerdictSummary(StrictModel):
    """Aggregate result. Findings are retained even when certification abstains."""

    verdict: Literal["PASS", "FAIL", "ABSTAIN"]
    governing_clause_id: str | None = None
    governing_margin: float | None = Field(default=None, allow_inf_nan=False)
    governing_failure_clause_id: str | None = None
    governing_abstain_clause_id: str | None = None
    tightest_pass_clause_id: str | None = None
    missing_required_clause_ids: tuple[str, ...] = ()
    clause_results: tuple[ClauseCheckResult, ...]


def aggregate_clause_results(
    results: tuple[ClauseCheckResult, ...] | list[ClauseCheckResult],
    *,
    required_clause_ids: tuple[str, ...] | list[str],
) -> ClauseVerdictSummary:
    """Aggregate results with ABSTAIN > FAIL > PASS and stable tie-breaking.

    Only VERIFIED or INDEPENDENTLY_REPRODUCED findings are authoritative
    for governing PASS/FAIL selection. A required unverified result blocks
    certification but remains visible in clause_results.
    """
    rows = tuple(results)
    if not required_clause_ids:
        raise ValueError("REQUIRED_CLAUSE_CONTRACT_MUST_NOT_BE_EMPTY")
    ids = [row.clause_id for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("DUPLICATE_CLAUSE_RESULT_ID")

    required = tuple(sorted(set(required_clause_ids)))
    required_set = set(required)
    for row in rows:
        if row.clause_id in required_set and not row.required:
            raise ValueError("CLAUSE_REQUIRED_FLAG_CONTRACT_MISMATCH")
        if row.required and row.clause_id not in required_set:
            raise ValueError("CLAUSE_REQUIRED_FLAG_CONTRACT_MISMATCH")
    missing = tuple(clause_id for clause_id in required if clause_id not in set(ids))

    required_rows = [row for row in rows if row.clause_id in set(required)]
    unresolved = [
        row for row in required_rows
        if row.status == "ABSTAIN"
        or (row.status == "NOT_APPLICABLE" and not row.applicability_reason)
        or row.verification_status == "NOT_VERIFIED"
    ]

    authoritative_fails = [
        row for row in rows
        if row.clause_id in set(required)
        and row.status == "FAIL"
        and row.verification_status in {"VERIFIED", "INDEPENDENTLY_REPRODUCED"}
    ]
    authoritative_passes = [
        row for row in rows
        if row.clause_id in set(required)
        and row.status == "PASS"
        and row.verification_status in {"VERIFIED", "INDEPENDENTLY_REPRODUCED"}
        and row.margin is not None
    ]

    failure = min(
        authoritative_fails,
        key=lambda row: (row.margin if row.margin is not None else float("inf"),
                         row.clause_id, row.axis or "", row.load_combo_id or ""),
        default=None,
    )
    passed = min(
        authoritative_passes,
        key=lambda row: (row.margin, row.clause_id, row.axis or "", row.load_combo_id or ""),
        default=None,
    )

    abstain_candidates = sorted(
        unresolved,
        key=lambda row: (row.clause_id, row.axis or "", row.load_combo_id or ""),
    )
    governing_abstain = abstain_candidates[0] if abstain_candidates else None

    if missing or unresolved:
        verdict: Literal["PASS", "FAIL", "ABSTAIN"] = "ABSTAIN"
    elif failure is not None:
        verdict = "FAIL"
    else:
        verdict = "PASS"

    return ClauseVerdictSummary(
        verdict=verdict,
        governing_clause_id=(
            governing_abstain.clause_id if verdict == "ABSTAIN" and governing_abstain
            else (missing[0] if verdict == "ABSTAIN" and missing
                  else (failure.clause_id if verdict == "FAIL"
                        else (passed.clause_id if passed else None)))
        ),
        governing_margin=(
            None if verdict == "ABSTAIN"
            else (failure.margin if verdict == "FAIL" and failure else
                  (passed.margin if verdict == "PASS" and passed else None))
        ),
        governing_failure_clause_id=failure.clause_id if failure else None,
        governing_abstain_clause_id=governing_abstain.clause_id if governing_abstain else (
            missing[0] if missing else None
        ),
        tightest_pass_clause_id=passed.clause_id if passed else None,
        missing_required_clause_ids=missing,
        clause_results=rows,
    )
