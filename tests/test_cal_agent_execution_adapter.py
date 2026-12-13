import pytest

from cal.agent_execution import (
    ArtifactStatus,
    DeterministicEngineeringError,
    PinnedExecutionConfig,
    RunMode,
    RunnerTimeoutError,
    Verdict,
)
from tessera_adapters.cal_agent_execution import CALAgentExecutionAdapter
from tessera_core.candidate_evaluation import CandidateProposal, EnclosureCheck
from tessera_core.template_routing import TemplateVerdict


class FixedProposer:
    def __init__(self, proposal):
        self.proposal = proposal
        self.calls = 0

    def propose(self, item_id, context):
        self.calls += 1
        if callable(self.proposal):
            return self.proposal(self.calls)
        return self.proposal


def proposal(*, confidence=0.95, dcr=0.6, radius=0.1):
    return CandidateProposal(
        item_id="BAY-01",
        params={"dcr": dcr},
        box_radii={"dcr": radius},
        confidence=confidence,
    )


def make_adapter(
    *,
    run_mode=RunMode.CERTIFIED_PILOT,
    approved=True,
    check_fn=None,
    scope_validator=None,
    max_probes=4,
):
    config = PinnedExecutionConfig(
        run_id="villa-run-001",
        template_id="ksa_villa_standard",
        template_version="1.0.0",
        preset_id="ksa_villa_standard_v1",
        run_mode=run_mode,
        limit_tau=1.0,
        max_splits=8,
        max_probes=max_probes,
        max_local=8,
        max_agent_retries=1,
    )
    return CALAgentExecutionAdapter(
        config=config,
        scope_validator=scope_validator or (lambda _candidate: True),
        lipschitz_validator=lambda _params, _radii, _bounds: True,
        check_fn=check_fn or (lambda params: EnclosureCheck(True, params["dcr"])),
        lipschitz_bounds={"dcr": 1.0},
        template_approved=approved,
        min_confidence=0.75,
    )


def execute(adapter, proposer, *, human_audited=False):
    return adapter.execute(
        item_id="BAY-01",
        context={"story": 1.0},
        proposer=proposer,
        human_audited=human_audited,
    )


def test_villa_candidate_runs_through_tessera_gate_and_cal_stamp():
    adapter = make_adapter()
    result = execute(adapter, FixedProposer(proposal()))
    assert result.execution.verdict is Verdict.PASS
    assert result.execution.worst_case_dcr == pytest.approx(0.7)
    assert result.tessera_gate.verdict is TemplateVerdict.PASS
    assert result.artifact.artifact_status is ArtifactStatus.CERTIFIED
    assert result.artifact.professional_approval.value == "PENDING"
    assert len(result.artifact.manifest_sha256) == 64


def test_shadow_candidate_never_becomes_certified():
    adapter = make_adapter(run_mode=RunMode.SHADOW)
    result = execute(adapter, FixedProposer(proposal()))
    assert result.execution.verdict is Verdict.PASS
    assert result.artifact.artifact_status is ArtifactStatus.SHADOW_ONLY


def test_unapproved_template_pass_remains_draft_unverified():
    adapter = make_adapter(approved=False)
    result = execute(adapter, FixedProposer(proposal()), human_audited=True)
    assert result.execution.verdict is Verdict.PASS
    assert result.artifact.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED


def test_out_of_scope_candidate_abstains_and_is_not_retraining_eligible():
    adapter = make_adapter(scope_validator=lambda _candidate: False)
    result = execute(adapter, FixedProposer(proposal()), human_audited=True)
    assert result.execution.verdict is Verdict.ABSTAIN
    assert result.artifact.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert not result.artifact.eligible_for_retrain


def test_enclosure_failure_is_fail_and_not_certified():
    adapter = make_adapter()
    result = execute(adapter, FixedProposer(proposal(dcr=1.1, radius=0.2)))
    assert result.execution.verdict is Verdict.FAIL
    assert result.execution.worst_case_dcr == pytest.approx(1.3)
    assert result.artifact.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED


def test_malformed_proposer_output_retries_once():
    proposer = FixedProposer(
        lambda call: None if call == 1 else proposal()
    )
    result = execute(make_adapter(), proposer)
    assert proposer.calls == 2
    assert result.execution.retries_used == 1
    assert result.execution.verdict is Verdict.PASS


def test_runner_timeout_is_retried_once_by_cal_controller():
    calls = 0

    def check(params):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RunnerTimeoutError("solver timed out")
        return EnclosureCheck(True, params["dcr"])

    result = execute(make_adapter(check_fn=check), FixedProposer(proposal()))
    assert calls == 2
    assert result.execution.retries_used == 1
    assert result.execution.verdict is Verdict.PASS


def test_deterministic_engineering_error_is_fail_without_retry():
    calls = 0

    def check(_params):
        nonlocal calls
        calls += 1
        raise DeterministicEngineeringError("invalid deterministic model")

    result = execute(make_adapter(check_fn=check), FixedProposer(proposal()))
    assert calls == 1
    assert result.execution.retries_used == 0
    assert result.execution.verdict is Verdict.FAIL
    assert result.artifact.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED


def test_low_confidence_is_abstain_not_fail_or_pass():
    result = execute(make_adapter(), FixedProposer(proposal(confidence=0.2)))
    assert result.execution.verdict is Verdict.ABSTAIN
    assert result.artifact.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert not result.artifact.eligible_for_retrain


def test_one_probe_cap_prevents_runner_retry():
    calls = 0

    def check(params):
        nonlocal calls
        calls += 1
        raise RunnerTimeoutError("timeout")

    result = execute(make_adapter(check_fn=check, max_probes=1), FixedProposer(proposal()))
    assert calls == 1
    assert result.execution.verdict is Verdict.ABSTAIN
    assert result.execution.retries_used == 0



class PerItemProposer:
    def __init__(self):
        self.calls = []

    def propose(self, item_id, context):
        self.calls.append(item_id)
        return CandidateProposal(
            item_id=item_id,
            params={"dcr": context["dcr"]},
            box_radii={"dcr": context.get("radius", 0.1)},
            confidence=0.95,
        )


def test_template_batch_aggregates_verdicts_and_queues_failures():
    adapter = make_adapter()
    batch = adapter.execute_batch(
        items=(("BAY-01", {"dcr": 0.6}), ("BAY-02", {"dcr": 1.2})),
        proposer=PerItemProposer(),
    )
    assert batch.verdict is Verdict.FAIL
    assert batch.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert batch.triage_item_ids == ("BAY-02",)
    assert len(batch.manifest_sha256) == 64


def test_template_batch_uses_abstain_fail_pass_precedence():
    adapter = make_adapter(
        scope_validator=lambda candidate: candidate.item_id != "BAY-01"
    )
    batch = adapter.execute_batch(
        items=(
            ("BAY-01", {"dcr": 0.6}),
            ("BAY-02", {"dcr": 1.2}),
            ("BAY-03", {"dcr": 0.4}),
        ),
        proposer=PerItemProposer(),
    )
    assert batch.verdict is Verdict.ABSTAIN
    assert batch.triage_item_ids == ("BAY-01", "BAY-02")
    assert batch.retrain_eligible_item_ids == ()


def test_batch_budget_exhaustion_abstains_pending_items_without_proposing():
    proposer = PerItemProposer()
    adapter = make_adapter(max_probes=1)
    batch = adapter.execute_batch(
        items=(
            ("BAY-01", {"dcr": 0.6}),
            ("BAY-02", {"dcr": 0.5}),
        ),
        proposer=proposer,
    )
    assert proposer.calls == ["BAY-01"]
    assert batch.verdict is Verdict.ABSTAIN
    assert batch.items[1].execution.reason_codes == ("BUDGET_EXHAUSTED",)


def test_all_pass_audited_template_batch_is_computationally_certified():
    adapter = make_adapter()
    batch = adapter.execute_batch(
        items=(("BAY-01", {"dcr": 0.6}), ("BAY-02", {"dcr": 0.5})),
        proposer=PerItemProposer(),
        human_audited_item_ids=frozenset({"BAY-01", "BAY-02"}),
    )
    assert batch.verdict is Verdict.PASS
    assert batch.artifact_status is ArtifactStatus.CERTIFIED
    assert batch.retrain_eligible_item_ids == ("BAY-01", "BAY-02")
    assert batch.triage_item_ids == ()


def test_invalid_batch_context_is_rejected_before_any_proposer_call():
    proposer = PerItemProposer()
    adapter = make_adapter()
    with pytest.raises(ValueError, match="PROPOSER_CONTEXT_INVALID"):
        adapter.execute_batch(
            items=(("BAY-01", {"dcr": 0.5}), ("BAY-02", None)),
            proposer=proposer,
        )
    assert proposer.calls == []
