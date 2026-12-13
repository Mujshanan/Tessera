import math

import pytest

from tessera_core.pilot_metrics import aggregate_pilot_metrics, build_pilot_metrics
from tessera_core.run_audit import RunMode, finalize_run
from tessera_core.template_routing import TemplateVerdict


H, I, X, E = "a" * 64, "b" * 64, "c" * 64, "d" * 64


def make_run(mode=RunMode.SHADOW, run_id="PILOT-001"):
    return finalize_run(
        run_id=run_id,
        run_mode=mode,
        template_id="villa_slab",
        template_version="2.1.0",
        contract_sha256=H,
        implementation_sha256=I,
        input_sha256=X,
        scope_slack_config={"max_probes": 20},
        item_results=(
            {"item_id": "A", "verdict": TemplateVerdict.PASS, "quantities": {}},
            {"item_id": "B", "verdict": TemplateVerdict.PASS, "quantities": {}},
            {"item_id": "C", "verdict": TemplateVerdict.FAIL, "quantities": {}},
            {"item_id": "D", "verdict": TemplateVerdict.ABSTAIN, "reasons": ["OUT_OF_SCOPE"]},
        ),
        template_approved_for_pilot=True,
    )


def test_pilot_metrics_separate_coverage_pass_and_certified_rates():
    metrics = build_pilot_metrics(make_run(RunMode.CERTIFIED_PILOT), item_audits=[])
    assert metrics.values["coverage_rate"] == pytest.approx(0.75)
    assert metrics.values["pass_rate"] == pytest.approx(0.50)
    assert metrics.values["certified_pass_rate"] == pytest.approx(0.50)
    assert metrics.values["abstain_rate"] == pytest.approx(0.25)
    assert metrics.values["fail_rate"] == pytest.approx(0.25)
    assert metrics.values["abstain_causes"] == {"OUT_OF_SCOPE": 1}


def test_shadow_certified_pass_rate_is_not_applicable():
    metrics = build_pilot_metrics(make_run(), item_audits=[])
    assert metrics.values["certified_pass_rate"] is None


def test_false_feasible_uses_only_independently_audited_passes():
    metrics = build_pilot_metrics(
        make_run(),
        item_audits=[
            {"item_id": "A", "reference_audited": True, "reference_verdict": TemplateVerdict.PASS, "reference_verifier_id": "independent-checker-v1", "reference_evidence_sha256": E},
            {"item_id": "B", "reference_audited": True, "reference_verdict": TemplateVerdict.FAIL, "reference_verifier_id": "independent-checker-v1", "reference_evidence_sha256": E},
        ],
    )
    assert metrics.values["false_feasible_count"] == 1
    assert metrics.values["false_feasible_audited_pass_count"] == 2
    assert metrics.values["false_feasible_rate"] == pytest.approx(0.5)
    assert metrics.values["false_feasible_status"] == "MEASURED"
    assert metrics.values["reference_audit_coverage"] == 1.0


def test_unverified_passes_do_not_get_reported_as_zero_false_feasible():
    metrics = build_pilot_metrics(make_run(), item_audits=[])
    assert metrics.values["false_feasible_rate"] is None
    assert metrics.values["false_feasible_status"] == "NOT_MEASURED"
    assert metrics.values["false_feasible_count"] == 0


def test_reference_abstain_is_unresolved_not_a_confirmed_false_feasible():
    metrics = build_pilot_metrics(
        make_run(),
        item_audits=[
            {"item_id": "A", "reference_audited": True, "reference_verdict": TemplateVerdict.ABSTAIN, "reference_verifier_id": "independent-checker-v1", "reference_evidence_sha256": E},
        ],
    )
    assert metrics.values["false_feasible_count"] == 0
    assert metrics.values["false_feasible_rate"] is None
    assert metrics.values["false_feasible_status"] == "NOT_MEASURED"
    assert metrics.values["reference_unresolved_pass_count"] == 1


def test_escalation_review_median_and_p95_are_reported_separately():
    metrics = build_pilot_metrics(
        make_run(),
        item_audits=[
            {"item_id": "C", "review_minutes": 12},
            {"item_id": "D", "review_minutes": 40},
        ],
    )
    assert metrics.values["escalation_resolution_minutes"]["FAIL"]["median"] == 12
    assert metrics.values["escalation_resolution_minutes"]["ABSTAIN"]["p95"] == 40


def test_net_review_hours_saved_counts_all_pilot_cost_components():
    metrics = build_pilot_metrics(
        make_run(),
        item_audits=[],
        baseline_manual_hours=10,
        pilot_setup_hours=1,
        exception_triage_hours=2,
        verification_hours=1.5,
        manifest_audit_hours=0.5,
    )
    assert metrics.values["pilot_hours"]["total"] == 5
    assert metrics.values["net_review_hours_saved"] == 5


@pytest.mark.parametrize("bad", [math.nan, math.inf, -1, True])
def test_invalid_time_inputs_rejected(bad):
    with pytest.raises(ValueError):
        build_pilot_metrics(make_run(), item_audits=[], pilot_setup_hours=bad)


def test_unknown_or_duplicate_item_audit_rejected():
    with pytest.raises(ValueError, match="unknown"):
        build_pilot_metrics(
            make_run(),
            item_audits=[{"item_id": "NOT-IN-RUN", "reference_audited": False}],
        )
    with pytest.raises(ValueError, match="duplicate"):
        build_pilot_metrics(
            make_run(),
            item_audits=[
                {"item_id": "A", "reference_audited": False},
                {"item_id": "A", "reference_audited": False},
            ],
        )


def test_audited_item_requires_independent_verdict():
    with pytest.raises(ValueError, match="independent"):
        build_pilot_metrics(
            make_run(),
            item_audits=[{"item_id": "A", "reference_audited": True}],
        )


def test_metric_report_is_bound_to_source_manifest_and_stratum():
    metrics = build_pilot_metrics(make_run(), item_audits=[])
    assert metrics.source_manifest_sha256 == make_run().manifest_sha256
    assert metrics.values["stratification"] == {
        "run_mode": "shadow",
        "template_id": "villa_slab",
        "template_version": "2.1.0",
    }
    assert len(metrics.metrics_sha256) == 64
    assert metrics.values["artifact_integrity"] is True


def test_abstain_rows_remain_isolated_from_retraining():
    metrics = build_pilot_metrics(make_run(), item_audits=[])
    assert metrics.values["abstain_retraining_contamination_count"] == 0



def test_abstain_in_retrain_eligible_bucket_is_counted_as_contamination():
    from dataclasses import replace
    from tessera_core.run_audit import RetrainingBucket

    run = make_run()
    rows = list(run.artifact_rows)
    abstain_index = next(i for i, row in enumerate(rows) if row.verdict is TemplateVerdict.ABSTAIN)
    rows[abstain_index] = replace(rows[abstain_index], retraining_bucket=RetrainingBucket.RETRAIN_ELIGIBLE)
    contaminated = replace(run, artifact_rows=tuple(rows))
    metrics = build_pilot_metrics(contaminated, item_audits=[])
    assert metrics.values["abstain_retraining_contamination_count"] == 1



def test_audited_reference_requires_verifier_identity_and_evidence_hash():
    with pytest.raises(ValueError, match="reference_verifier_id"):
        build_pilot_metrics(
            make_run(),
            item_audits=[{
                "item_id": "A",
                "reference_audited": True,
                "reference_verdict": TemplateVerdict.PASS,
                "reference_evidence_sha256": E,
            }],
        )
    with pytest.raises(ValueError, match="reference_evidence_sha256"):
        build_pilot_metrics(
            make_run(),
            item_audits=[{
                "item_id": "A",
                "reference_audited": True,
                "reference_verdict": TemplateVerdict.PASS,
                "reference_verifier_id": "independent-checker-v1",
                "reference_evidence_sha256": "not-a-hash",
            }],
        )


def test_metrics_digest_binds_reference_evidence_and_item_review_records():
    first = build_pilot_metrics(
        make_run(),
        item_audits=[{
            "item_id": "A",
            "reference_audited": True,
            "reference_verdict": TemplateVerdict.PASS,
            "reference_verifier_id": "independent-checker-v1",
            "reference_evidence_sha256": E,
        }, {"item_id": "C", "review_minutes": 15}],
    )
    second = build_pilot_metrics(
        make_run(),
        item_audits=[{
            "item_id": "A",
            "reference_audited": True,
            "reference_verdict": TemplateVerdict.PASS,
            "reference_verifier_id": "independent-checker-v1",
            "reference_evidence_sha256": "e" * 64,
        }, {"item_id": "C", "review_minutes": 15}],
    )
    assert first.metrics_sha256 != second.metrics_sha256
    assert first.values["reference_audit_records"][0]["reference_evidence_sha256"] == E
    assert first.values["escalation_review_records"][0]["review_minutes"] == 15


def test_aggregate_recomputes_rates_and_never_pools_modes_or_versions():
    shadow_a = build_pilot_metrics(make_run(run_id="SHADOW-1"), item_audits=[])
    shadow_b = build_pilot_metrics(make_run(run_id="SHADOW-2"), item_audits=[])
    pilot = build_pilot_metrics(
        make_run(RunMode.CERTIFIED_PILOT, run_id="PILOT-1"),
        item_audits=[],
    )
    aggregates = aggregate_pilot_metrics([shadow_a, shadow_b, pilot])
    assert len(aggregates) == 2
    shadow = next(x for x in aggregates if x.run_mode is RunMode.SHADOW)
    certified = next(x for x in aggregates if x.run_mode is RunMode.CERTIFIED_PILOT)
    assert shadow.values["run_count"] == 2
    assert shadow.values["item_count"] == 8
    assert shadow.values["coverage_rate"] == pytest.approx(0.75)
    assert shadow.values["certified_pass_rate"] is None
    assert certified.values["certified_pass_rate"] == pytest.approx(0.50)


def test_aggregate_recomputes_escalation_percentiles_from_item_records():
    first = build_pilot_metrics(
        make_run(run_id="RUN-A"),
        item_audits=[{"item_id": "C", "review_minutes": 10}],
    )
    second = build_pilot_metrics(
        make_run(run_id="RUN-B"),
        item_audits=[{"item_id": "D", "review_minutes": 90}],
    )
    aggregate, = aggregate_pilot_metrics([first, second])
    assert aggregate.values["escalation_resolution_minutes"]["FAIL"]["median"] == 90
    assert aggregate.values["escalation_resolution_minutes"]["FAIL"]["p95"] == 90
    assert aggregate.values["escalation_resolution_minutes"]["ABSTAIN"]["median"] is None


def test_aggregate_net_savings_is_unmeasured_if_any_baseline_is_missing():
    first = build_pilot_metrics(
        make_run(run_id="RUN-A"), item_audits=[], baseline_manual_hours=10
    )
    second = build_pilot_metrics(make_run(run_id="RUN-B"), item_audits=[])
    aggregate, = aggregate_pilot_metrics([first, second])
    assert aggregate.values["baseline_manual_hours"] is None
    assert aggregate.values["net_review_hours_saved"] is None


def test_aggregate_rejects_empty_or_duplicate_run_inputs():
    with pytest.raises(ValueError, match="non-empty"):
        aggregate_pilot_metrics([])
    report = build_pilot_metrics(make_run(), item_audits=[])
    with pytest.raises(ValueError, match="unique"):
        aggregate_pilot_metrics([report, report])
