import pytest

from tessera_core.release_control import (
    ApprovalRecord,
    ApprovalStatus,
    EvidenceStatus,
    ReleasePolicy,
    authorize_export,
)
from tessera_core.run_audit import RunMode, finalize_run
from tessera_core.template_routing import TemplateVerdict


H = "a" * 64
I = "b" * 64
X = "c" * 64


def make_audit(mode=RunMode.CERTIFIED_PILOT, verdict=TemplateVerdict.PASS):
    return finalize_run(
        run_id="RUN-RELEASE-01",
        run_mode=mode,
        template_id="steel_connection",
        template_version="1.2.0",
        contract_sha256=H,
        implementation_sha256=I,
        input_sha256=X,
        scope_slack_config={"split_budget": 128},
        item_results=(
            {"item_id": "J1", "verdict": verdict, "quantities": {"steel_mass_kg": 12.5}},
        ),
        template_approved_for_pilot=True,
    )


def policy():
    return ReleasePolicy(
        approved_template_versions=frozenset({("steel_connection", "1.2.0")}),
        required_approval_roles=frozenset({"checker", "eor"}),
    )


def approvals():
    return (
        ApprovalRecord("checker", ApprovalStatus.APPROVED, "checker-01"),
        ApprovalRecord("eor", ApprovalStatus.APPROVED, "eor-01"),
    )


def release(audit=None, **overrides):
    args = dict(
        audit=audit or make_audit(),
        selected_artifact_ids=("RUN-RELEASE-01:J1",),
        policy=policy(),
        approvals=approvals(),
        evidence_status=EvidenceStatus.VERIFIED,
        revision_is_current=True,
    )
    args.update(overrides)
    return authorize_export(**args)


def test_all_release_conditions_allow_selected_certified_row():
    decision = release()
    assert decision.allowed
    assert decision.reasons == ()


def test_shadow_run_never_releases():
    decision = release(audit=make_audit(mode=RunMode.SHADOW))
    assert not decision.allowed
    assert "RUN_NOT_CERTIFIED_PILOT" in decision.reasons


@pytest.mark.parametrize("verdict", [TemplateVerdict.FAIL, TemplateVerdict.ABSTAIN])
def test_nonpass_rows_never_release(verdict):
    decision = release(audit=make_audit(verdict=verdict))
    assert not decision.allowed
    assert any(reason.startswith("ARTIFACT_NOT_CERTIFIED:") for reason in decision.reasons)


def test_unapproved_exact_template_version_blocks_release():
    unapproved = ReleasePolicy(
        approved_template_versions=frozenset({("steel_connection", "2.0.0")}),
        required_approval_roles=frozenset({"checker", "eor"}),
    )
    decision = release(policy=unapproved)
    assert not decision.allowed
    assert "TEMPLATE_VERSION_NOT_APPROVED" in decision.reasons


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        (EvidenceStatus.INVALID, "EVIDENCE_INVALID"),
        (EvidenceStatus.STALE, "EVIDENCE_STALE"),
    ],
)
def test_invalid_or_stale_cal_evidence_blocks_release(evidence, expected):
    decision = release(evidence_status=evidence)
    assert not decision.allowed
    assert expected in decision.reasons


def test_stale_source_revision_blocks_release():
    decision = release(revision_is_current=False)
    assert not decision.allowed
    assert "SOURCE_REVISION_STALE" in decision.reasons


def test_missing_or_pending_approvals_block_release():
    decision = release(approvals=(ApprovalRecord("checker", ApprovalStatus.APPROVED, "c1"),))
    assert not decision.allowed
    assert "APPROVAL_MISSING:eor" in decision.reasons


def test_rejected_approval_blocks_release_even_if_another_approver_approved():
    decision = release(approvals=(
        ApprovalRecord("checker", ApprovalStatus.APPROVED, "c1"),
        ApprovalRecord("eor", ApprovalStatus.REJECTED, "e1"),
        ApprovalRecord("eor", ApprovalStatus.APPROVED, "e2"),
    ))
    assert not decision.allowed
    assert "APPROVAL_REJECTED:eor" in decision.reasons


def test_unknown_or_duplicate_artifact_selection_blocks_release():
    unknown = release(selected_artifact_ids=("missing",))
    duplicate = release(selected_artifact_ids=("RUN-RELEASE-01:J1", "RUN-RELEASE-01:J1"))
    assert not unknown.allowed
    assert any(reason.startswith("UNKNOWN_ARTIFACT_IDS:") for reason in unknown.reasons)
    assert not duplicate.allowed
    assert "DUPLICATE_ARTIFACT_SELECTION" in duplicate.reasons


def test_empty_selection_blocks_release():
    decision = release(selected_artifact_ids=())
    assert not decision.allowed
    assert "EMPTY_OR_INVALID_SELECTION" in decision.reasons


def test_release_requires_typed_evidence_and_revision_state():
    assert not release(evidence_status="VERIFIED").allowed
    assert not release(revision_is_current=1).allowed
