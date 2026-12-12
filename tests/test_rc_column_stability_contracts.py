import pytest
from pydantic import ValidationError

from test_aci318_section import _design
from tessera_core.rc_column_slenderness import RCColumnEffectiveLengthEvidence
from tessera_core.rc_column_stability_contracts import (
    REQUIRED_STABILITY_CLAUSES,
    AxisStabilityInput,
    RCColumnStabilityInput,
    RCColumnStabilityReviewEvidence,
    StabilityClauseApplicability,
    evaluate_rc_column_stability_applicability,
)


def _lengths():
    return RCColumnEffectiveLengthEvidence(
        effective_length_about_x_mm=2475.0,
        effective_length_about_y_mm=2600.0,
        structural_model_record_id="MODEL-001",
        x_effective_length_basis_record_id="KX-001",
        y_effective_length_basis_record_id="KY-001",
    )


def _stability_input(design):
    return RCColumnStabilityInput(
        design_input_sha256=design.fingerprint(),
        x_axis=AxisStabilityInput(
            axis="X", effective_length_mm=2475.0,
            effective_length_basis_record_id="KX-001",
            end_moment_1_kNm=design.mx_end_1_uls_kNm,
            end_moment_2_kNm=design.mx_end_2_uls_kNm,
            end_moment_sign_convention="SIGNED_VALUES_REQUIRING_REVIEW",
            load_combination_id=design.load_combination_id,
        ),
        y_axis=AxisStabilityInput(
            axis="Y", effective_length_mm=2600.0,
            effective_length_basis_record_id="KY-001",
            end_moment_1_kNm=design.my_end_1_uls_kNm,
            end_moment_2_kNm=design.my_end_2_uls_kNm,
            end_moment_sign_convention="SIGNED_VALUES_REQUIRING_REVIEW",
            load_combination_id=design.load_combination_id,
        ),
        frame_classification=design.frame_classification,
        frame_classification_record_id="FRAME-001",
        story_or_global_stability_model_record_id="GLOBAL-MODEL-001",
    )


def _review(dispositions=None):
    dispositions = dispositions or {}
    return RCColumnStabilityReviewEvidence(
        code_edition="ACI-318-25-SI",
        jurisdiction_and_amendments="Test-only; not adopted project basis",
        code_source_record_id="ACI-SOURCE-RECORD",
        code_source_sha256="a" * 64,
        errata_review_record_id="ERRATA-REVIEW-001",
        frame_classification_record_id="FRAME-001",
        story_or_global_stability_model_record_id="GLOBAL-MODEL-001",
        load_combination_record_id="LOAD-COMBINATION-RECORD",
        end_moment_convention_record_id="END-MOMENT-CONVENTION-001",
        stiffness_basis_record_id="STIFFNESS-BASIS-REVIEW-001",
        clause_reviews=tuple(
            StabilityClauseApplicability(
                clause_id=clause,
                disposition=dispositions.get(clause, "APPLICABLE"),
                rationale="Reviewed applicability decision",
                source_record_id="REVIEW-" + clause,
                reviewed_by="qualified-reviewer",
                reviewed_on="2026-12-12",
            )
            for clause in REQUIRED_STABILITY_CLAUSES
        ),
    )


def _evaluate(dispositions=None):
    design = _design()
    return evaluate_rc_column_stability_applicability(
        design, _lengths(), _stability_input(design), _review(dispositions)
    )


def test_complete_reviewed_stability_inputs_are_ready_only_for_equation_review():
    result = _evaluate()
    assert result.status == "READY_FOR_EQUATION_REVIEW"
    assert result.applicable_clauses == tuple(sorted(REQUIRED_STABILITY_CLAUSES))
    assert result.scope == "APPLICABILITY_AND_INPUT_READINESS_ONLY_NOT_CODE_COMPLIANCE"


def test_missing_clause_review_abstains():
    design = _design()
    review = _review()
    payload = review.model_dump()
    payload["clause_reviews"] = payload["clause_reviews"][:-1]
    incomplete = RCColumnStabilityReviewEvidence.model_validate(payload)
    result = evaluate_rc_column_stability_applicability(
        design, _lengths(), _stability_input(design), incomplete
    )
    assert result.status == "ABSTAIN"
    assert len(result.missing_clauses) == 1
    assert "STABILITY_CLAUSE_REVIEW_MISSING" in result.reason_codes


def test_unresolved_clause_applicability_abstains():
    clause = REQUIRED_STABILITY_CLAUSES[0]
    result = _evaluate({clause: "UNRESOLVED"})
    assert result.status == "ABSTAIN"
    assert clause in result.unresolved_clauses


def test_all_clauses_explicitly_not_applicable_is_not_applicable_not_pass():
    result = _evaluate({clause: "NOT_APPLICABLE" for clause in REQUIRED_STABILITY_CLAUSES})
    assert result.status == "NOT_APPLICABLE"


def test_mixed_applicable_and_not_applicable_clauses_are_ready_for_review():
    dispositions = {REQUIRED_STABILITY_CLAUSES[-1]: "NOT_APPLICABLE"}
    result = _evaluate(dispositions)
    assert result.status == "READY_FOR_EQUATION_REVIEW"
    assert result.not_applicable_clauses == (REQUIRED_STABILITY_CLAUSES[-1],)


def test_stability_input_fingerprint_mismatch_abstains():
    design = _design()
    changed = _stability_input(design).model_copy(update={"design_input_sha256": "b" * 64})
    result = evaluate_rc_column_stability_applicability(
        design, _lengths(), changed, _review()
    )
    assert result.status == "ABSTAIN"
    assert "STABILITY_DESIGN_FINGERPRINT_MISMATCH" in result.reason_codes


def test_axis_specific_effective_length_mismatch_abstains():
    design = _design()
    changed = _stability_input(design).model_copy(
        update={"x_axis": _stability_input(design).x_axis.model_copy(
            update={"effective_length_mm": 2400.0}
        )}
    )
    result = evaluate_rc_column_stability_applicability(
        design, _lengths(), changed, _review()
    )
    assert result.status == "ABSTAIN"
    assert "STABILITY_X_EFFECTIVE_LENGTH_MISMATCH" in result.reason_codes


def test_axes_must_have_matching_load_combination():
    design = _design()
    payload = _stability_input(design).model_dump()
    payload["y_axis"]["load_combination_id"] = "OTHER-COMBO"
    with pytest.raises(ValidationError, match="STABILITY_AXIS_LOAD_COMBINATION_MISMATCH"):
        RCColumnStabilityInput.model_validate(payload)


def test_duplicate_clause_reviews_are_rejected():
    review = _review().model_dump()
    review["clause_reviews"] = review["clause_reviews"] + (review["clause_reviews"][0],)
    with pytest.raises(ValidationError, match="STABILITY_DUPLICATE_CLAUSE_REVIEW"):
        RCColumnStabilityReviewEvidence.model_validate(review)


def test_nonfinite_end_moments_are_rejected():
    design = _design()
    payload = _stability_input(design).model_dump()
    payload["x_axis"]["end_moment_1_kNm"] = float("nan")
    with pytest.raises(ValidationError):
        RCColumnStabilityInput.model_validate(payload)
