"""Evidence contracts and fail-closed applicability gates for CC-001 stability.

This module deliberately contains no ACI stability equations. It validates
reviewed applicability decisions and the provenance needed before a separately
reviewed equation implementation can run. A READY result is not a design
verdict or proof that the source interpretation is correct.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tessera_core.rc_column import RCColumnDesignInput
from tessera_core.rc_column_slenderness import RCColumnEffectiveLengthEvidence


REQUIRED_STABILITY_CLAUSES = (
    "ACI-318-25-SI-6.2.5.1",
    "ACI-318-25-SI-6.2.5.3",
    "ACI-318-25-SI-6.6.4.4.4",
    "ACI-318-25-SI-6.6.4.5",
    "ACI-318-25-SI-6.6.4.6",
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class StabilityClauseApplicability(StrictModel):
    clause_id: str = Field(min_length=1)
    disposition: Literal["APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED"]
    rationale: str = Field(min_length=1)
    source_record_id: str = Field(min_length=1)
    reviewed_by: str = Field(min_length=1)
    reviewed_on: str = Field(pattern=r"^\\d{4}-\\d{2}-\\d{2}$")


class RCColumnStabilityReviewEvidence(StrictModel):
    """Human-reviewed applicability and model provenance; no equations."""

    schema_id: Literal["CC001-STABILITY-REVIEW-EVIDENCE-0.1"] = (
        "CC001-STABILITY-REVIEW-EVIDENCE-0.1"
    )
    code_edition: Literal["ACI-318-25-SI"]
    jurisdiction_and_amendments: str = Field(min_length=1)
    code_source_record_id: str = Field(min_length=1)
    code_source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    errata_review_record_id: str = Field(min_length=1)
    frame_classification_record_id: str = Field(min_length=1)
    story_or_global_stability_model_record_id: str = Field(min_length=1)
    load_combination_record_id: str = Field(min_length=1)
    end_moment_convention_record_id: str = Field(min_length=1)
    stiffness_basis_record_id: str = Field(min_length=1)
    clause_reviews: tuple[StabilityClauseApplicability, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_clause_reviews(self):
        ids = [item.clause_id for item in self.clause_reviews]
        if len(ids) != len(set(ids)):
            raise ValueError("STABILITY_DUPLICATE_CLAUSE_REVIEW")
        unknown = sorted(set(ids) - set(REQUIRED_STABILITY_CLAUSES))
        if unknown:
            raise ValueError("STABILITY_UNKNOWN_CLAUSE_REVIEW:" + ",".join(unknown))
        return self


class AxisStabilityInput(StrictModel):
    axis: Literal["X", "Y"]
    effective_length_mm: float = Field(gt=0, allow_inf_nan=False)
    effective_length_basis_record_id: str = Field(min_length=1)
    end_moment_1_kNm: float = Field(allow_inf_nan=False)
    end_moment_2_kNm: float = Field(allow_inf_nan=False)
    end_moment_sign_convention: Literal[
        "SAME_SIGN_SINGLE_CURVATURE",
        "OPPOSITE_SIGN_DOUBLE_CURVATURE",
        "SIGNED_VALUES_REQUIRING_REVIEW",
    ]
    load_combination_id: str = Field(min_length=1)


class RCColumnStabilityInput(StrictModel):
    """Axis-specific stability inputs, bound to the declared design snapshot."""

    schema_id: Literal["CC001-STABILITY-INPUT-0.1"] = "CC001-STABILITY-INPUT-0.1"
    design_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    x_axis: AxisStabilityInput
    y_axis: AxisStabilityInput
    frame_classification: Literal["BRACED", "UNBRACED"]
    frame_classification_record_id: str = Field(min_length=1)
    story_or_global_stability_model_record_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_axes(self):
        if self.x_axis.axis != "X" or self.y_axis.axis != "Y":
            raise ValueError("STABILITY_AXIS_IDENTITY_MISMATCH")
        if self.x_axis.load_combination_id != self.y_axis.load_combination_id:
            raise ValueError("STABILITY_AXIS_LOAD_COMBINATION_MISMATCH")
        return self


class RCColumnStabilityApplicabilityResult(StrictModel):
    schema_id: Literal["CC001-STABILITY-APPLICABILITY-0.1"] = (
        "CC001-STABILITY-APPLICABILITY-0.1"
    )
    design_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    stability_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["READY_FOR_EQUATION_REVIEW", "ABSTAIN", "NOT_APPLICABLE"]
    applicable_clauses: tuple[str, ...]
    not_applicable_clauses: tuple[str, ...]
    unresolved_clauses: tuple[str, ...]
    missing_clauses: tuple[str, ...]
    reason_codes: tuple[str, ...]
    scope: Literal["APPLICABILITY_AND_INPUT_READINESS_ONLY_NOT_CODE_COMPLIANCE"] = (
        "APPLICABILITY_AND_INPUT_READINESS_ONLY_NOT_CODE_COMPLIANCE"
    )


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def evaluate_rc_column_stability_applicability(
    design: RCColumnDesignInput,
    effective_lengths: RCColumnEffectiveLengthEvidence,
    stability_input: RCColumnStabilityInput,
    review: RCColumnStabilityReviewEvidence,
) -> RCColumnStabilityApplicabilityResult:
    """Validate prerequisites and reviewed applicability; never calculate design."""
    reasons: list[str] = []
    if stability_input.design_input_sha256 != design.fingerprint():
        reasons.append("STABILITY_DESIGN_FINGERPRINT_MISMATCH")
    if stability_input.frame_classification != design.frame_classification:
        reasons.append("STABILITY_FRAME_CLASSIFICATION_MISMATCH")
    if stability_input.x_axis.effective_length_mm != effective_lengths.effective_length_about_x_mm:
        reasons.append("STABILITY_X_EFFECTIVE_LENGTH_MISMATCH")
    if stability_input.y_axis.effective_length_mm != effective_lengths.effective_length_about_y_mm:
        reasons.append("STABILITY_Y_EFFECTIVE_LENGTH_MISMATCH")
    if stability_input.x_axis.effective_length_basis_record_id != effective_lengths.x_effective_length_basis_record_id:
        reasons.append("STABILITY_X_EFFECTIVE_LENGTH_BASIS_MISMATCH")
    if stability_input.y_axis.effective_length_basis_record_id != effective_lengths.y_effective_length_basis_record_id:
        reasons.append("STABILITY_Y_EFFECTIVE_LENGTH_BASIS_MISMATCH")
    if stability_input.frame_classification_record_id != review.frame_classification_record_id:
        reasons.append("STABILITY_FRAME_MODEL_PROVENANCE_MISMATCH")
    if stability_input.story_or_global_stability_model_record_id != review.story_or_global_stability_model_record_id:
        reasons.append("STABILITY_GLOBAL_MODEL_PROVENANCE_MISMATCH")
    if stability_input.x_axis.load_combination_id != design.load_combination_id:
        reasons.append("STABILITY_LOAD_COMBINATION_MISMATCH")
    expected_moments = (
        (stability_input.x_axis.end_moment_1_kNm, design.mx_end_1_uls_kNm, "STABILITY_X_END_MOMENT_1_MISMATCH"),
        (stability_input.x_axis.end_moment_2_kNm, design.mx_end_2_uls_kNm, "STABILITY_X_END_MOMENT_2_MISMATCH"),
        (stability_input.y_axis.end_moment_1_kNm, design.my_end_1_uls_kNm, "STABILITY_Y_END_MOMENT_1_MISMATCH"),
        (stability_input.y_axis.end_moment_2_kNm, design.my_end_2_uls_kNm, "STABILITY_Y_END_MOMENT_2_MISMATCH"),
    )
    for supplied, declared, reason in expected_moments:
        if supplied != declared:
            reasons.append(reason)
    if review.jurisdiction_and_amendments != design.jurisdiction_and_amendments:
        reasons.append("STABILITY_JURISDICTION_BASIS_MISMATCH")

    review_by_id = {item.clause_id: item for item in review.clause_reviews}
    missing = tuple(sorted(set(REQUIRED_STABILITY_CLAUSES) - set(review_by_id)))
    applicable = tuple(sorted(
        clause for clause, item in review_by_id.items()
        if item.disposition == "APPLICABLE"
    ))
    not_applicable = tuple(sorted(
        clause for clause, item in review_by_id.items()
        if item.disposition == "NOT_APPLICABLE"
    ))
    unresolved = tuple(sorted(
        clause for clause, item in review_by_id.items()
        if item.disposition == "UNRESOLVED"
    ))
    if missing:
        reasons.append("STABILITY_CLAUSE_REVIEW_MISSING")
    if unresolved:
        reasons.append("STABILITY_CLAUSE_APPLICABILITY_UNRESOLVED")
    if reasons:
        status = "ABSTAIN"
    elif not applicable and not missing and not unresolved:
        status = "NOT_APPLICABLE"
    else:
        status = "READY_FOR_EQUATION_REVIEW"

    return RCColumnStabilityApplicabilityResult(
        design_input_sha256=design.fingerprint(),
        stability_input_sha256=_fingerprint(stability_input.model_dump(mode="json")),
        review_evidence_sha256=_fingerprint(review.model_dump(mode="json")),
        status=status,
        applicable_clauses=applicable,
        not_applicable_clauses=not_applicable,
        unresolved_clauses=unresolved,
        missing_clauses=missing,
        reason_codes=tuple(sorted(set(reasons))),
    )
