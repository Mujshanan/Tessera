import pytest

from tessera_core.surrogate_qualification import (
    QualificationStatus,
    SurrogateBenchmarkMetrics,
    SurrogateQualificationThresholds,
    qualify_surrogate,
)


def thresholds(**overrides):
    values = {
        "boundary_max_abs_error": 0.05,
        "boundary_false_accept_rate_max": 0.0,
        "boundary_false_reject_rate_max": 0.10,
        "derivative_max_relative_error": 0.10,
        "spearman_min": 0.90,
        "kendall_min": 0.80,
        "pareto_recall_min": 0.95,
        "false_pareto_rate_max": 0.05,
        "hypervolume_gap_max": 0.05,
        "horizon_reset_rate_max": 0.10,
        "abstain_rate_max": 0.10,
        "exact_solver_savings_ratio_min": 0.20,
    }
    values.update(overrides)
    return SurrogateQualificationThresholds(**values)


def metrics(**overrides):
    values = {
        "sample_count": 500,
        "boundary_sample_count": 100,
        "derivative_sample_count": 100,
        "ood_cases_included": True,
        "screening_margin_validated": True,
        "boundary_max_abs_error": 0.03,
        "boundary_false_accept_rate": 0.0,
        "boundary_false_reject_rate": 0.04,
        "derivative_max_relative_error": 0.07,
        "spearman_min": 0.95,
        "kendall_min": 0.88,
        "pareto_recall": 0.98,
        "false_pareto_rate": 0.02,
        "hypervolume_gap": 0.03,
        "fallback_rate": 0.15,
        "break_even_fallback_rate": 0.30,
        "horizon_reset_rate": 0.03,
        "abstain_rate": 0.02,
        "exact_solver_savings_ratio": 0.40,
    }
    values.update(overrides)
    return SurrogateBenchmarkMetrics(**values)


def test_complete_benchmark_qualifies_for_screening_only():
    result = qualify_surrogate(metrics(), thresholds())
    assert result.status == QualificationStatus.PASS
    assert not result.failed_criteria
    assert not result.missing_criteria


def test_boundary_false_acceptance_fails_qualification():
    result = qualify_surrogate(
        metrics(boundary_false_accept_rate=0.01), thresholds()
    )
    assert result.status == QualificationStatus.FAIL
    assert "boundary_false_accept_rate" in result.failed_criteria


def test_derivative_error_and_pareto_recall_are_independent_gates():
    result = qualify_surrogate(
        metrics(derivative_max_relative_error=0.20, pareto_recall=0.70),
        thresholds(),
    )
    assert result.status == QualificationStatus.FAIL
    assert "derivative_max_relative_error" in result.failed_criteria
    assert "pareto_recall" in result.failed_criteria


def test_fallback_equal_to_break_even_fails_strict_economic_gate():
    result = qualify_surrogate(
        metrics(fallback_rate=0.30, break_even_fallback_rate=0.30),
        thresholds(),
    )
    assert result.status == QualificationStatus.FAIL
    assert "fallback_rate_below_break_even" in result.failed_criteria


def test_missing_ood_coverage_abstains():
    result = qualify_surrogate(metrics(ood_cases_included=False), thresholds())
    assert result.status == QualificationStatus.ABSTAIN
    assert "ood_cases_included" in result.missing_criteria


def test_missing_required_metric_abstains():
    result = qualify_surrogate(metrics(pareto_recall=None), thresholds())
    assert result.status == QualificationStatus.ABSTAIN
    assert "pareto_recall" in result.missing_criteria


def test_missing_margin_validation_abstains():
    result = qualify_surrogate(
        metrics(screening_margin_validated=False), thresholds()
    )
    assert result.status == QualificationStatus.ABSTAIN
    assert "screening_margin_validated" in result.missing_criteria


def test_metric_ranges_are_validated():
    with pytest.raises(ValueError, match="BOUNDARY_FALSE_ACCEPT_RATE_OUT_OF_RANGE"):
        qualify_surrogate(
            metrics(boundary_false_accept_rate=1.2), thresholds()
        )


def test_failed_criterion_takes_precedence_over_missing_criterion():
    result = qualify_surrogate(
        metrics(boundary_false_accept_rate=0.2, pareto_recall=None),
        thresholds(),
    )
    assert result.status == QualificationStatus.FAIL
    assert "boundary_false_accept_rate" in result.failed_criteria
    assert "pareto_recall" in result.missing_criteria
