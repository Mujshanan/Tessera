"""Fail-closed candidate evaluation contract.

A proposer supplies trial values and an uncertainty box. Trusted scope
validation, deterministic checks and validated derivative bounds determine
the verdict. Proposal metadata can never certify a candidate.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
import math
from typing import Callable, Protocol

from .template_routing import TemplateVerdict
from .run_audit import RetrainingBucket, retraining_bucket


@dataclass(frozen=True)
class CandidateProposal:
    item_id: str
    params: Mapping[str, float]
    box_radii: Mapping[str, float]
    confidence: float


@dataclass(frozen=True)
class GateDecision:
    item_id: str
    verdict: TemplateVerdict
    worst_case_dcr: float | None
    reasons: tuple[str, ...]
    retraining_bucket: RetrainingBucket


class CandidateProposer(Protocol):
    def propose(self, item_id: str, context: Mapping[str, float]) -> CandidateProposal:
        """Propose values only; this interface has no certification authority."""
        ...


@dataclass(frozen=True)
class EnclosureCheck:
    code_ok: bool
    center_dcr: float


ScopeValidator = Callable[[CandidateProposal], bool]
LipschitzValidator = Callable[[Mapping[str, float], Mapping[str, float], Mapping[str, float]], bool]
DeterministicCheck = Callable[[Mapping[str, float]], EnclosureCheck]


def _abstain(item_id: str, *reasons: str) -> GateDecision:
    return GateDecision(
        item_id=item_id,
        verdict=TemplateVerdict.ABSTAIN,
        worst_case_dcr=None,
        reasons=tuple(reasons) or ("UNRESOLVED_CANDIDATE",),
        retraining_bucket=RetrainingBucket.ABSTAIN_ISOLATED,
    )


def _valid_numeric_mapping(values: Mapping[str, float], *, nonnegative: bool) -> bool:
    if not isinstance(values, Mapping) or not values:
        return False
    for key, value in values.items():
        if not isinstance(key, str) or not key:
            return False
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if not math.isfinite(value) or (nonnegative and value < 0):
            return False
    return True


def evaluate_candidate(
    proposal: CandidateProposal,
    *,
    scope_validator: ScopeValidator,
    lipschitz_validator: LipschitzValidator,
    check_fn: DeterministicCheck,
    lipschitz_bounds: Mapping[str, float],
    limit_tau: float = 1.0,
    min_confidence: float = 0.75,
    probes_used: int = 1,
    max_probes: int = 16,
    human_audited: bool = False,
    propagate_exceptions: tuple[type[BaseException], ...] = (),
) -> GateDecision:
    """Apply trusted scope, finite-input and enclosure checks, then gate.

    Lipschitz bounds must be independently justified over the entire proposal
    box by the injected trusted validator. Missing or extra bound keys are
    rejected rather than treated as zero; an unvalidated bound always ABSTAINS.
    """
    item_id = getattr(proposal, "item_id", "")
    if not isinstance(item_id, str) or not item_id:
        return _abstain("UNKNOWN_ITEM", "INVALID_ITEM_ID")
    if not isinstance(proposal, CandidateProposal):
        return _abstain(item_id, "INVALID_PROPOSAL_TYPE")
    if not callable(scope_validator) or not callable(lipschitz_validator) or not callable(check_fn):
        return _abstain(item_id, "INVALID_VALIDATOR_OR_CHECK")
    if not isinstance(propagate_exceptions, tuple) or any(
        not isinstance(item, type) or not issubclass(item, BaseException)
        for item in propagate_exceptions
    ):
        return _abstain(item_id, "INVALID_EXCEPTION_PROPAGATION_POLICY")
    if isinstance(limit_tau, bool) or not isinstance(limit_tau, (int, float)) or not math.isfinite(limit_tau) or limit_tau <= 0:
        return _abstain(item_id, "INVALID_LIMIT_TAU")
    if isinstance(min_confidence, bool) or not isinstance(min_confidence, (int, float)) or not math.isfinite(min_confidence) or not 0 <= min_confidence <= 1:
        return _abstain(item_id, "INVALID_MIN_CONFIDENCE")
    if isinstance(probes_used, bool) or not isinstance(probes_used, int) or probes_used < 0:
        return _abstain(item_id, "INVALID_PROBE_COUNT")
    if isinstance(max_probes, bool) or not isinstance(max_probes, int) or max_probes < 1:
        return _abstain(item_id, "INVALID_MAX_PROBES")
    if not isinstance(human_audited, bool):
        return _abstain(item_id, "INVALID_AUDIT_FLAG")

    confidence = proposal.confidence
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        return _abstain(item_id, "INVALID_PROPOSER_CONFIDENCE")
    if confidence < min_confidence:
        return _abstain(item_id, "LOW_PROPOSER_CONFIDENCE")
    if probes_used > max_probes:
        return _abstain(item_id, "PROBE_BUDGET_EXHAUSTED")

    if not _valid_numeric_mapping(proposal.params, nonnegative=False):
        return _abstain(item_id, "INVALID_OR_NONFINITE_PARAMETERS")
    if not _valid_numeric_mapping(proposal.box_radii, nonnegative=True):
        return _abstain(item_id, "INVALID_OR_NONFINITE_BOX_RADII")
    if not _valid_numeric_mapping(lipschitz_bounds, nonnegative=True):
        return _abstain(item_id, "INVALID_OR_NONFINITE_LIPSCHITZ_BOUNDS")
    parameter_keys = set(proposal.params)
    if set(proposal.box_radii) != parameter_keys:
        return _abstain(item_id, "BOX_AXES_DO_NOT_MATCH_PARAMETERS")
    if set(lipschitz_bounds) != parameter_keys:
        return _abstain(item_id, "LIPSCHITZ_BOUNDS_INCOMPLETE_OR_EXTRA")

    try:
        in_scope = scope_validator(proposal)
    except Exception as exc:
        if isinstance(exc, propagate_exceptions):
            raise
        return _abstain(item_id, f"SCOPE_VALIDATION_ERROR:{type(exc).__name__}")
    if not isinstance(in_scope, bool) or not in_scope:
        return _abstain(item_id, "OUT_OF_SCOPE_OR_SCOPE_UNRESOLVED")

    try:
        bounds_valid = lipschitz_validator(proposal.params, proposal.box_radii, lipschitz_bounds)
    except Exception as exc:
        if isinstance(exc, propagate_exceptions):
            raise
        return _abstain(item_id, f"LIPSCHITZ_VALIDATION_ERROR:{type(exc).__name__}")
    if not isinstance(bounds_valid, bool) or not bounds_valid:
        return _abstain(item_id, "LIPSCHITZ_BOUNDS_NOT_VALIDATED_OVER_BOX")

    try:
        checked = check_fn(proposal.params)
    except Exception as exc:
        if isinstance(exc, propagate_exceptions):
            raise
        return _abstain(item_id, f"DETERMINISTIC_CHECK_ERROR:{type(exc).__name__}")
    if not isinstance(checked, EnclosureCheck) or not isinstance(checked.code_ok, bool):
        return _abstain(item_id, "INVALID_DETERMINISTIC_CHECK_RESULT")
    center = checked.center_dcr
    if isinstance(center, bool) or not isinstance(center, (int, float)) or not math.isfinite(center) or center < 0:
        return _abstain(item_id, "NONFINITE_OR_INVALID_CENTER_DCR")

    slack = sum(float(lipschitz_bounds[key]) * float(proposal.box_radii[key]) for key in parameter_keys)
    worst_case = float(center) + slack
    if not math.isfinite(slack) or not math.isfinite(worst_case):
        return _abstain(item_id, "NONFINITE_ENCLOSURE")

    if not checked.code_ok or worst_case > limit_tau:
        return GateDecision(
            item_id, TemplateVerdict.FAIL, worst_case,
            ("DETERMINISTIC_CHECK_FAILED" if not checked.code_ok else "ENCLOSURE_LIMIT_EXCEEDED",),
            retraining_bucket(TemplateVerdict.FAIL, human_audited=human_audited),
        )

    verdict = TemplateVerdict.PASS
    return GateDecision(
        item_id, verdict, worst_case, (),
        retraining_bucket(verdict, human_audited=human_audited),
    )
