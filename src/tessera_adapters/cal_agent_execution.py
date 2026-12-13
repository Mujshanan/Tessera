"""Bridge Tessera villa candidate evaluation through the CAL bounded controller.

Tessera supplies the domain-specific proposer, scope policy, enclosure validator,
and deterministic engineering check. CAL enforces execution budgets, retry policy,
verdict reduction, pre-stamp invariants, and the hash-bound artifact record.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Callable

from cal.agent_execution import (
    AgentExecutionController,
    CandidateProposal as CALCandidateProposal,
    DeterministicEngineeringError,
    DeterministicEvidence,
    ExecutionDecision,
    MalformedProposalError,
    PinnedExecutionConfig,
    RunnerTimeoutError,
    StampedArtifactRecord,
    TransientIOError,
    create_stamped_record,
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
