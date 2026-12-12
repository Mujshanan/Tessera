"""Independent CAL verifier for the bounded axis slenderness screen."""
from __future__ import annotations
from typing import Any, Mapping
from cal import TaskSpec, Verdict, VerificationResult
from tessera_core.rc_column_slenderness_screen import AxisSlendernessInput, evaluate_axis_slenderness
from tessera_core.rc_column_slenderness_screen_verifier import independently_verify_axis_slenderness

class RCColumnSlendernessScreenVerifier:
    verifier_id = "tessera.rc-column.slenderness-screen-independent-parity"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            raw = task.inputs["axis_input"]
            axis_input = AxisSlendernessInput.model_validate(raw)
            supplied = output["screen_result"]
            production = evaluate_axis_slenderness(axis_input).model_dump(mode="json")
            if supplied != production:
                raise ArithmeticError("screen result differs from reconstructed production result")
            reference = independently_verify_axis_slenderness(raw, supplied)
            if not reference.get("verified"):
                return VerificationResult(verdict=Verdict.FAIL, verifier_id=self.verifier_id,
                    reason="Independent slenderness arithmetic parity failed.",
                    evidence={"mismatches":reference.get("mismatches",[]),
                              "verification_scope":"INDEPENDENT_SLENDERNESS_SCREEN_ARITHMETIC_PARITY",
                              "aci_code_compliance":"NOT_ASSESSED"})
            return VerificationResult(verdict=Verdict.PASS, verifier_id=self.verifier_id,
                reason="Axis slenderness screen independently reproduced; engineering disposition remains non-certifying.",
                evidence={"verification_scope":"INDEPENDENT_SLENDERNESS_SCREEN_ARITHMETIC_PARITY",
                          "screen_status":supplied["status"],"screen_reason_codes":supplied["reason_codes"],
                          "aci_code_compliance":"NOT_ASSESSED","aci_rule_source_review":"NOT_CONFIRMED",
                          "design_release":"BLOCKED"})
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            return VerificationResult(verdict=Verdict.ABSTAIN, verifier_id=self.verifier_id,
                reason=f"Slenderness screen verification abstained: {type(exc).__name__}: {exc}",
                evidence={"verification_scope":"INDEPENDENT_SLENDERNESS_SCREEN_ARITHMETIC_PARITY",
                          "aci_code_compliance":"NOT_ASSESSED","design_release":"BLOCKED"})
