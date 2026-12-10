"""Fail-closed candidate governance contracts for exact engineering evaluations.

This module records gate outcomes and eligibility. It does not run solvers,
perform structural checks, train surrogates, or select an engineering design.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
import re


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class GateStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ABSTAIN = "ABSTAIN"


class ReferenceStatus(str, Enum):
    NOT_RUN = "NOT_RUN"
    PASS = "PASS"
    FAIL = "FAIL"


class CALStatus(str, Enum):
    NOT_RUN = "NOT_RUN"
    PASS = "PASS"
    FAIL = "FAIL"
    ABSTAIN = "ABSTAIN"


class HorizonStatus(str, Enum):
    IN_HORIZON = "IN_HORIZON"
    RESET_REQUIRED = "RESET_REQUIRED"
    BREACHED = "BREACHED"


class Disposition(str, Enum):
    ABSTAIN = "ABSTAIN"
    FAIL_BOUNDS = "FAIL_BOUNDS"
    PASS = "PASS"


@dataclass(frozen=True)
class GateResult:
    """One deterministic gate result with traceable evidence references."""

    name: str
    status: GateStatus
    evidence_refs: tuple[str, ...]
    reason: str

    def validate(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("GATE_NAME_REQUIRED")
        if not isinstance(self.status, GateStatus):
            raise TypeError("GATE_STATUS_INVALID")
        if not isinstance(self.evidence_refs, tuple):
            raise TypeError("GATE_EVIDENCE_REFS_MUST_BE_TUPLE")
        if any(not isinstance(ref, str) or not ref.strip() for ref in self.evidence_refs):
            raise ValueError("GATE_EVIDENCE_REF_INVALID")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("GATE_REASON_REQUIRED")
        if self.status in {GateStatus.PASS, GateStatus.FAIL} and not self.evidence_refs:
            raise ValueError("DECISIVE_GATE_REQUIRES_EVIDENCE")


@dataclass(frozen=True)
class CandidateEvaluation:
    """Evidence-bound outcome for one immutable candidate input fingerprint."""

    candidate_id: str
    input_fingerprint: str
    geometry: GateResult | None
    numerical: GateResult | None
    structural: GateResult | None
    reference_status: ReferenceStatus
    cal_status: CALStatus
    horizon_status: HorizonStatus
    reference_run_id: str | None = None
    cal_evidence_ref: str | None = None
    surrogate_screened: bool = False

    def validate(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise ValueError("CANDIDATE_ID_REQUIRED")
        if not isinstance(self.input_fingerprint, str) or not _SHA256.fullmatch(
            self.input_fingerprint
        ):
            raise ValueError("CANDIDATE_INPUT_FINGERPRINT_INVALID")
        for name in ("geometry", "numerical", "structural"):
            gate = getattr(self, name)
            if gate is not None:
                if not isinstance(gate, GateResult):
                    raise TypeError(f"{name.upper()}_GATE_TYPE_INVALID")
                gate.validate()
                if gate.name != name:
                    raise ValueError(f"{name.upper()}_GATE_NAME_MISMATCH")
        if not isinstance(self.reference_status, ReferenceStatus):
            raise TypeError("REFERENCE_STATUS_INVALID")
        if not isinstance(self.cal_status, CALStatus):
            raise TypeError("CAL_STATUS_INVALID")
        if not isinstance(self.horizon_status, HorizonStatus):
            raise TypeError("HORIZON_STATUS_INVALID")
        if self.reference_status != ReferenceStatus.NOT_RUN:
            if not isinstance(self.reference_run_id, str) or not self.reference_run_id.strip():
                raise ValueError("REFERENCE_RESULT_REQUIRES_RUN_ID")
        elif self.reference_run_id is not None:
            raise ValueError("UNRUN_REFERENCE_CANNOT_CARRY_RUN_ID")
        if self.cal_status in {CALStatus.PASS, CALStatus.FAIL}:
            if not isinstance(self.cal_evidence_ref, str) or not self.cal_evidence_ref.strip():
                raise ValueError("DECISIVE_CAL_RESULT_REQUIRES_EVIDENCE")
        elif self.cal_evidence_ref is not None:
            raise ValueError("NONDECISIVE_CAL_RESULT_CANNOT_CARRY_EVIDENCE_REF")
        if not isinstance(self.surrogate_screened, bool):
            raise TypeError("SURROGATE_SCREENED_MUST_BE_BOOLEAN")

    @property
    def reset_required(self) -> bool:
        """Control action required before any final PASS can be issued."""
        return self.horizon_status == HorizonStatus.RESET_REQUIRED

    def disposition(self) -> Disposition:
        """Resolve a fail-closed status; reset is an action, not a disposition.

        Missing/invalid evidence, an explicit abstention, or a horizon breach
        abstains. A requested horizon reset also abstains until re-anchoring
        produces a new evaluation. Explicit failed bounds fail. Only complete
        passing gates plus exact reference and CAL PASS can pass.
        """
        self.validate()
        gates = (self.geometry, self.numerical, self.structural)
        if (
            any(gate is None for gate in gates)
            or any(gate.status == GateStatus.ABSTAIN for gate in gates if gate is not None)
            or self.reference_status == ReferenceStatus.NOT_RUN
            or self.cal_status in {CALStatus.NOT_RUN, CALStatus.ABSTAIN}
            or self.horizon_status in {HorizonStatus.RESET_REQUIRED, HorizonStatus.BREACHED}
        ):
            return Disposition.ABSTAIN

        if (
            any(gate.status == GateStatus.FAIL for gate in gates if gate is not None)
            or self.reference_status == ReferenceStatus.FAIL
            or self.cal_status == CALStatus.FAIL
        ):
            return Disposition.FAIL_BOUNDS

        return Disposition.PASS

    @property
    def verified_pareto_eligible(self) -> bool:
        """Only exact, fully gated PASS candidates may enter a verified front."""
        return (
            self.reference_status == ReferenceStatus.PASS
            and self.cal_status == CALStatus.PASS
            and self.disposition() == Disposition.PASS
        )


def reference_cache_key(
    *, candidate_input_fingerprint: str, solver_identity: dict, ruleset_fingerprint: str
) -> str:
    """Stable cache identity for an exact reference evaluation.

    Candidate input, solver identity/version and verification rules all
    participate. A change to any one invalidates the cached reference result.
    """
    if not isinstance(candidate_input_fingerprint, str) or not _SHA256.fullmatch(
        candidate_input_fingerprint
    ):
        raise ValueError("CANDIDATE_INPUT_FINGERPRINT_INVALID")
    if not isinstance(ruleset_fingerprint, str) or not _SHA256.fullmatch(
        ruleset_fingerprint
    ):
        raise ValueError("RULESET_FINGERPRINT_INVALID")
    if not isinstance(solver_identity, dict) or not solver_identity:
        raise ValueError("SOLVER_IDENTITY_REQUIRED")
    encoded = json.dumps(
        {
            "candidate_input_fingerprint": candidate_input_fingerprint,
            "solver_identity": solver_identity,
            "ruleset_fingerprint": ruleset_fingerprint,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
