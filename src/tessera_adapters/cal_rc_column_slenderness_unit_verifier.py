"""CAL verifier for unit-tagged §6.2.5.1 slenderness evidence."""
from __future__ import annotations
from typing import Any, Mapping
from cal import TaskSpec, Verdict, VerificationResult
from tessera_core.rc_column_slenderness_units import AxisUnitTaggedInput, normalize_axis_input

class RCColumnSlendernessUnitVerifier:
    verifier_id = "tessera.rc-column.slenderness-unit-boundary"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            payload = task.inputs["axis_input"]
            tagged = AxisUnitTaggedInput.model_validate(payload)
            normalized = normalize_axis_input(tagged)
            supplied = output["normalized_axis_input"]
            if supplied != normalized:
                raise ValueError("unit-normalized axis input differs from independent reconstruction")
            return VerificationResult(
                verdict=Verdict.PASS, verifier_id=self.verifier_id,
                reason="Unit-tagged length inputs independently normalized to canonical millimetres.",
                evidence={"scope":"UNIT_NORMALIZATION_PARITY_ONLY",
                          "source_units":normalized["source_units"],
                          "canonical_units":normalized["canonical_units"],
                          "aci_code_compliance":"NOT_ASSESSED"},
            )
        except (KeyError, TypeError, ValueError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN, verifier_id=self.verifier_id,
                reason=f"Slenderness unit-boundary verification abstained: {type(exc).__name__}: {exc}",
                evidence={"scope":"UNIT_NORMALIZATION_PARITY_ONLY","aci_code_compliance":"NOT_ASSESSED"},
            )
