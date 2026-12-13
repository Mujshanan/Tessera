"""CAL-registered independent verifier for the restricted AISC E3 W-column template."""
from __future__ import annotations

from typing import Any, Mapping

from cal import TaskSpec, Verdict, VerificationResult

from tessera_core.w_col_aisc360_braced import verify_w_col_result


class WColumnVerifier:
    verifier_id = "tessera.w-col-aisc360-e3-independent"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            if task.operation != "steel.w_col.aisc360.e3.evaluate":
                raise ValueError("UNSUPPORTED_TASK_OPERATION")
            expected_input = task.inputs["w_col_input"]
            result = output["result"]
            if not isinstance(result, Mapping) or dict(result.get("input", {})) != dict(expected_input):
                raise ValueError("TASK_INPUT_RESULT_BINDING_MISMATCH")
            checked = verify_w_col_result(result)
            if checked.get("cal_verdict") != "PASS":
                return VerificationResult(
                    verdict=Verdict.ABSTAIN,
                    verifier_id=self.verifier_id,
                    reason=str(checked.get("reason", "INDEPENDENT_VERIFICATION_REJECTED")),
                    evidence={"verification": checked},
                )
            engineering_verdict = result.get("verdict")
            verdict = {
                "PASS": Verdict.PASS,
                "FAIL": Verdict.FAIL,
                "ABSTAIN": Verdict.ABSTAIN,
            }.get(engineering_verdict)
            if verdict is None:
                return VerificationResult(
                    verdict=Verdict.ABSTAIN,
                    verifier_id=self.verifier_id,
                    reason="ENGINEERING_VERDICT_INVALID",
                    evidence={"verification": checked},
                )
            return VerificationResult(
                verdict=verdict,
                verifier_id=self.verifier_id,
                reason=f"INDEPENDENT_E3_VERIFICATION:{engineering_verdict}",
                evidence={
                    "verification": checked,
                    "template_id": result.get("template_id"),
                    "template_version": result.get("template_version"),
                    "clause_id": result.get("clause_id"),
                    "manifest_sha256": result.get("manifest_sha256"),
                    "input_sha256": result.get("input_sha256"),
                },
            )
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN,
                verifier_id=self.verifier_id,
                reason=f"INDEPENDENT_VERIFIER_INPUT_REJECTED:{type(exc).__name__}:{exc}",
                evidence={"task_input_hash": task.input_hash},
            )
