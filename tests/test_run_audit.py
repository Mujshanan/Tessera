import pytest

from tessera_core.run_audit import (
    ArtifactStatus,
    RetrainingBucket,
    RunMode,
    finalize_run,
    retraining_bucket,
    stamp_artifact_status,
)
from tessera_core.template_routing import TemplateVerdict


H = "a" * 64
I = "b" * 64
X = "c" * 64


@pytest.mark.parametrize("verdict", list(TemplateVerdict))
def test_shadow_never_certifies(verdict):
    assert stamp_artifact_status(
        RunMode.SHADOW, verdict, template_approved_for_pilot=True
    ) is ArtifactStatus.SHADOW_ONLY


@pytest.mark.parametrize("verdict", [TemplateVerdict.FAIL, TemplateVerdict.ABSTAIN])
def test_pilot_nonpass_never_certifies(verdict):
    assert stamp_artifact_status(
        RunMode.CERTIFIED_PILOT, verdict, template_approved_for_pilot=True
    ) is ArtifactStatus.DRAFT_UNVERIFIED


def test_pilot_pass_requires_approved_pinned_template():
    assert stamp_artifact_status(
        RunMode.CERTIFIED_PILOT, TemplateVerdict.PASS,
        template_approved_for_pilot=False,
    ) is ArtifactStatus.DRAFT_UNVERIFIED
    assert stamp_artifact_status(
        RunMode.CERTIFIED_PILOT, TemplateVerdict.PASS,
        template_approved_for_pilot=True,
    ) is ArtifactStatus.CERTIFIED


@pytest.mark.parametrize("bad_mode", ["shadow", "production", None, True])
def test_untyped_run_mode_is_rejected(bad_mode):
    with pytest.raises(ValueError, match="run_mode"):
        stamp_artifact_status(bad_mode, TemplateVerdict.PASS, template_approved_for_pilot=True)


def test_retraining_buckets_isolate_abstain_and_require_human_audit_for_pass():
    assert retraining_bucket(TemplateVerdict.ABSTAIN, human_audited=True) is RetrainingBucket.ABSTAIN_ISOLATED
    assert retraining_bucket(TemplateVerdict.FAIL, human_audited=True) is RetrainingBucket.VERIFIED_FAIL
    assert retraining_bucket(TemplateVerdict.PASS, human_audited=False) is RetrainingBucket.PASS_PENDING_AUDIT
    assert retraining_bucket(TemplateVerdict.PASS, human_audited=True) is RetrainingBucket.RETRAIN_ELIGIBLE


def make_audit(mode=RunMode.SHADOW, approved=True):
    return finalize_run(
        run_id="RUN-001",
        run_mode=mode,
        template_id="steel_connection",
        template_version="1.2.0",
        contract_sha256=H,
        implementation_sha256=I,
        input_sha256=X,
        scope_slack_config={"box_radii": {"shear_kn": 10.0}, "split_budget": 128},
        item_results=(
            {"item_id": "J1", "verdict": TemplateVerdict.PASS, "quantities": {"steel_mass_kg": 12.5}},
            {"item_id": "J2", "verdict": TemplateVerdict.FAIL, "quantities": {"steel_mass_kg": 15.0}},
            {"item_id": "J3", "verdict": TemplateVerdict.ABSTAIN, "reasons": ["OUT_OF_SCOPE"]},
        ),
        template_approved_for_pilot=approved,
        human_audited_item_ids=frozenset({"J1"}),
        human_review_hours=1.25,
    )


def test_shadow_rows_are_shadow_only_but_retain_internal_comparison_quantities():
    audit = make_audit()
    assert all(row.artifact_status is ArtifactStatus.SHADOW_ONLY for row in audit.artifact_rows)
    by_id = {row.item_id: row for row in audit.artifact_rows}
    assert by_id["J1"].quantities == {"steel_mass_kg": 12.5}
    assert by_id["J2"].quantities == {"steel_mass_kg": 15.0}
    assert not by_id["J3"].quantities
    assert all(row.manifest_sha256 == audit.manifest_sha256 for row in audit.artifact_rows)


def test_approved_pilot_certifies_only_pass_item_and_keeps_other_rows_draft():
    audit = make_audit(RunMode.CERTIFIED_PILOT, approved=True)
    by_id = {row.item_id: row for row in audit.artifact_rows}
    assert by_id["J1"].artifact_status is ArtifactStatus.CERTIFIED
    assert by_id["J1"].quantities == {"steel_mass_kg": 12.5}
    assert by_id["J2"].artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert by_id["J3"].artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    # Draft values remain inspectable internally; exporter policy blocks release.
    assert by_id["J2"].quantities == {"steel_mass_kg": 15.0}
    assert not by_id["J3"].quantities


def test_unapproved_template_never_emits_certified_artifact():
    audit = make_audit(RunMode.CERTIFIED_PILOT, approved=False)
    assert all(row.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED for row in audit.artifact_rows)


def test_manifest_changes_with_run_mode_and_gate_configuration():
    shadow = make_audit(RunMode.SHADOW)
    pilot = make_audit(RunMode.CERTIFIED_PILOT)
    assert shadow.manifest_sha256 != pilot.manifest_sha256


def test_telemetry_is_computed_from_item_outcomes():
    audit = make_audit()
    assert audit.telemetry["coverage_rate"] == pytest.approx(2 / 3)
    assert audit.telemetry["pass_rate"] == pytest.approx(1 / 3)
    assert audit.telemetry["abstain_rate"] == pytest.approx(1 / 3)
    assert audit.telemetry["fail_rate"] == pytest.approx(1 / 3)
    assert audit.telemetry["abstain_causes"] == {"OUT_OF_SCOPE": 1}
    assert audit.telemetry["human_review_hours"] == pytest.approx(1.25)


def test_empty_run_cannot_create_manifest_or_certified_artifacts():
    with pytest.raises(ValueError, match="non-empty"):
        finalize_run(
            run_id="RUN-EMPTY", run_mode=RunMode.CERTIFIED_PILOT,
            template_id="steel_connection", template_version="1.2.0",
            contract_sha256=H, implementation_sha256=I, input_sha256=X,
            scope_slack_config={}, item_results=(),
            template_approved_for_pilot=True,
        )
