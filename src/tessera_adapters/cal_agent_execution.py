"""Bridge Tessera villa candidate evaluation through the CAL bounded controller.

Tessera supplies the domain-specific proposer, scope policy, enclosure validator,
and deterministic engineering check. CAL enforces execution budgets, retry policy,
verdict reduction, pre-stamp invariants, and the hash-bound artifact record.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Callable

from cal.agent_execution import (
    AgentExecutionController,
    ArtifactStatus as CALArtifactStatus,
    CandidateProposal as CALCandidateProposal,
    DeterministicEngineeringError,
    DeterministicEvidence,
    ExecutionDecision,
    MalformedProposalError,
    PinnedExecutionConfig,
    RunnerTimeoutError,
    StampedArtifactRecord,
    TransientIOError,
    Verdict as CALVerdict,
    combine_verdicts,
    create_stamped_record,
    sha256_json,
)

from tessera_core.candidate_evaluation import (
    CandidateProposal,
    DeterministicCheck,
    GateDecision,
    LipschitzValidator,
    ScopeValidator,
    evaluate_candidate,
)



@dataclass(frozen=True, slots=True)
class CALTemplateBatchExecution:
    """Run-level outcome preserving every item decision and review disposition."""

    run_id: str
    template_id: str
    template_version: str
    preset_id: str
    verdict: CALVerdict
    artifact_status: CALArtifactStatus
    items: tuple[CALTemplateExecution, ...]
    triage_item_ids: tuple[str, ...]
    retrain_eligible_item_ids: tuple[str, ...]
    manifest_sha256: str


@dataclass(frozen=True, slots=True)
class CALTemplateExecution:
    """One candidate's CAL execution decision and immutable artifact stamp."""

    execution: ExecutionDecision
    artifact: StampedArtifactRecord
    tessera_gate: GateDecision | None


class CALAgentExecutionAdapter:
    """Route one villa-template candidate through CAL and Tessera's trusted checks.

    template_approved must come from a trusted template registry, never from
    the proposer or project model. EoR approval is intentionally not accepted here.
    """

    def __init__(
        self,
        *,
        config: PinnedExecutionConfig,
        scope_validator: ScopeValidator,
        lipschitz_validator: LipschitzValidator,
        check_fn: DeterministicCheck,
        lipschitz_bounds: Mapping[str, float],
        template_approved: bool,
        min_confidence: float = 0.75,
    ) -> None:
        if not isinstance(config, PinnedExecutionConfig):
            raise TypeError("CAL_PINNED_EXECUTION_CONFIG_REQUIRED")
        if not isinstance(template_approved, bool):
            raise TypeError("TRUSTED_TEMPLATE_APPROVAL_MUST_BE_BOOLEAN")
        if not isinstance(lipschitz_bounds, Mapping):
            raise TypeError("LIPSCHITZ_BOUNDS_MAPPING_REQUIRED")
        if not callable(scope_validator) or not callable(lipschitz_validator) or not callable(check_fn):
            raise TypeError("TRUSTED_VALIDATORS_AND_CHECK_REQUIRED")
        if (
            isinstance(min_confidence, bool)
            or not isinstance(min_confidence, (int, float))
            or not 0 <= min_confidence <= 1
        ):
            raise ValueError("MIN_CONFIDENCE_INVALID")
        self.config = config
        self.scope_validator = scope_validator
        self.lipschitz_validator = lipschitz_validator
        self.check_fn = check_fn
        self.lipschitz_bounds = dict(lipschitz_bounds)
        self.template_approved = template_approved
        self.min_confidence = float(min_confidence)
        self.controller = AgentExecutionController(config)

    def execute(
        self,
        *,
        item_id: str,
        context: Mapping[str, float],
        proposer: Any,
        human_audited: bool = False,
    ) -> CALTemplateExecution:
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("ITEM_ID_REQUIRED")
        if not isinstance(context, Mapping):
            raise TypeError("PROPOSER_CONTEXT_MUST_BE_MAPPING")
        if not isinstance(human_audited, bool):
            raise TypeError("HUMAN_AUDIT_FLAG_MUST_BE_BOOLEAN")
        last_gate: GateDecision | None = None

        def propose() -> CALCandidateProposal:
            if not callable(getattr(proposer, "propose", None)):
                raise MalformedProposalError("PROPOSER_INTERFACE_INVALID")
            try:
                proposal = proposer.propose(item_id, context)
            except (TransientIOError, RunnerTimeoutError, DeterministicEngineeringError):
                raise
            except Exception as exc:  # noqa: BLE001 - proposer failures are classified below
                raise MalformedProposalError(
                    f"PROPOSER_CALL_FAILED:{type(exc).__name__}"
                ) from exc
            if not isinstance(proposal, CandidateProposal):
                raise MalformedProposalError("PROPOSER_OUTPUT_TYPE_INVALID")
            if proposal.item_id != item_id:
                raise MalformedProposalError("PROPOSER_ITEM_ID_MISMATCH")
            return CALCandidateProposal(
                candidate_id=proposal.item_id,
                params=proposal.params,
                box_radii=proposal.box_radii,
                confidence=proposal.confidence,
            )

        def run(
            candidate: CALCandidateProposal,
            consume_split: Callable[[], bool],
        ) -> DeterministicEvidence:
            nonlocal last_gate
            tessera_candidate = CandidateProposal(
                item_id=candidate.candidate_id,
                params=candidate.params,
                box_radii=candidate.box_radii,
                confidence=candidate.confidence,
            )
            gate = evaluate_candidate(
                tessera_candidate,
                scope_validator=self.scope_validator,
                lipschitz_validator=self.lipschitz_validator,
                check_fn=self.check_fn,
                lipschitz_bounds=self.lipschitz_bounds,
                limit_tau=self.config.limit_tau,
                min_confidence=self.min_confidence,
                # CAL owns cumulative probe accounting across retries and candidates.
                probes_used=1,
                max_probes=self.config.max_probes,
                human_audited=human_audited,
                propagate_exceptions=(
                    TransientIOError,
                    RunnerTimeoutError,
                    DeterministicEngineeringError,
                ),
            )
            last_gate = gate
            evidence_payload = {
                "item_id": gate.item_id,
                "params": dict(candidate.params),
                "box_radii": dict(candidate.box_radii),
                "confidence": candidate.confidence,
                "lipschitz_bounds": self.lipschitz_bounds,
                "tessera_verdict": gate.verdict.value,
                "worst_case_dcr": gate.worst_case_dcr,
                "reason_codes": list(gate.reasons),
                "retraining_bucket": gate.retraining_bucket.value,
            }
            if gate.verdict.value == "ABSTAIN":
                return DeterministicEvidence(
                    code_ok=True,
                    center_dcr=0.0,
                    slack=0.0,
                    resolved=False,
                    reason_codes=gate.reasons or ("UNRESOLVED_TESSERA_GATE",),
                    evidence=evidence_payload,
                )
            worst_case = gate.worst_case_dcr
            if worst_case is None:
                return DeterministicEvidence(
                    code_ok=True, center_dcr=0.0, slack=0.0, resolved=False,
                    reason_codes=("MISSING_TESSERA_ENCLOSURE",),
                    evidence=evidence_payload,
                )
            return DeterministicEvidence(
                code_ok=gate.verdict.value == "PASS",
                center_dcr=float(worst_case),
                slack=0.0,
                resolved=True,
                reason_codes=gate.reasons,
                evidence=evidence_payload,
            )

        decision = self.controller.execute_one(
            propose, run, min_confidence=self.min_confidence
        )
        artifact = create_stamped_record(
            self.config,
            decision,
            template_approved=self.template_approved,
            human_audited=human_audited,
        )
        return CALTemplateExecution(
            execution=decision,
            artifact=artifact,
            tessera_gate=last_gate,
        )

    def execute_batch(
        self,
        *,
        items: Sequence[tuple[str, Mapping[str, float]]],
        proposer: Any,
        human_audited_item_ids: frozenset[str] = frozenset(),
    ) -> CALTemplateBatchExecution:
        """Execute a pinned template batch with shared run-level budgets.

        Pending items are not dispatched after a resource cap is reached; they
        receive explicit ABSTAIN records without invoking the proposer or runner.
        """
        if not isinstance(items, Sequence) or isinstance(items, (str, bytes)) or not items:
            raise ValueError("TEMPLATE_BATCH_ITEMS_REQUIRED")
        if not isinstance(human_audited_item_ids, frozenset) or any(
            not isinstance(item, str) or not item.strip()
            for item in human_audited_item_ids
        ):
            raise ValueError("HUMAN_AUDIT_ITEM_IDS_INVALID")
        item_ids = [item[0] for item in items if isinstance(item, tuple) and len(item) == 2]
        if len(item_ids) != len(items) or any(
            not isinstance(item, str) or not item.strip() for item in item_ids
        ):
            raise ValueError("TEMPLATE_BATCH_ITEM_INVALID")
        if len(item_ids) != len(set(item_ids)):
            raise ValueError("TEMPLATE_BATCH_ITEM_IDS_MUST_BE_UNIQUE")

        for item_id, context in items:
            if not isinstance(context, Mapping):
                raise ValueError(f"PROPOSER_CONTEXT_INVALID:{item_id}")

        results: list[CALTemplateExecution] = []
        for item_id, context in items:
            remaining = (
                self.controller.budgets.probes_used < self.config.max_probes
                and self.controller.budgets.local_used < self.config.max_local
                and self.controller.budgets.splits_used < self.config.max_splits
            )
            if remaining:
                result = self.execute(
                    item_id=item_id,
                    context=context,
                    proposer=proposer,
                    human_audited=item_id in human_audited_item_ids,
                )
            else:
                self.controller.budgets.budget_violation = True
                decision = ExecutionDecision(
                    run_id=self.config.run_id,
                    candidate_id=item_id,
                    verdict=CALVerdict.ABSTAIN,
                    worst_case_dcr=None,
                    reason_codes=("BUDGET_EXHAUSTED",),
                    evidence_sha256=None,
                    budget=self.controller.budgets.snapshot,
                    retries_used=0,
                )
                result = CALTemplateExecution(
                    execution=decision,
                    artifact=create_stamped_record(
                        self.config,
                        decision,
                        template_approved=self.template_approved,
                        human_audited=False,
                    ),
                    tessera_gate=None,
                )
            results.append(result)

        verdict = combine_verdicts([item.execution.verdict for item in results])
        if self.config.run_mode.value == "shadow":
            artifact_status = CALArtifactStatus.SHADOW_ONLY
        elif all(
            item.artifact.artifact_status is CALArtifactStatus.CERTIFIED
            for item in results
        ):
            artifact_status = CALArtifactStatus.CERTIFIED
        else:
            artifact_status = CALArtifactStatus.DRAFT_UNVERIFIED
        triage_ids = tuple(
            item.execution.candidate_id for item in results
            if item.execution.verdict is not CALVerdict.PASS
        )
        retrain_ids = tuple(
            item.execution.candidate_id for item in results
            if item.artifact.eligible_for_retrain
        )
        manifest_payload = {
            "schema": "tessera.cal_template_batch.v1",
            "run_id": self.config.run_id,
            "template_id": self.config.template_id,
            "template_version": self.config.template_version,
            "preset_id": self.config.preset_id,
            "run_mode": self.config.run_mode.value,
            "verdict": verdict.value,
            "artifact_status": artifact_status.value,
            "items": [
                {
                    "item_id": item.execution.candidate_id,
                    "verdict": item.execution.verdict.value,
                    "artifact_status": item.artifact.artifact_status.value,
                    "manifest_sha256": item.artifact.manifest_sha256,
                    "reason_codes": list(item.execution.reason_codes),
                    "eligible_for_retrain": item.artifact.eligible_for_retrain,
                }
                for item in results
            ],
        }
        return CALTemplateBatchExecution(
            run_id=self.config.run_id,
            template_id=self.config.template_id,
            template_version=self.config.template_version,
            preset_id=self.config.preset_id,
            verdict=verdict,
            artifact_status=artifact_status,
            items=tuple(results),
            triage_item_ids=triage_ids,
            retrain_eligible_item_ids=retrain_ids,
            manifest_sha256=sha256_json(manifest_payload),
        )
