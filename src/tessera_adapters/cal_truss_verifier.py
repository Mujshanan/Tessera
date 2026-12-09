"""CAL child-process verifier for Tessera's declared three-member truss."""
from __future__ import annotations

from typing import Any, Mapping

from cal import TaskSpec, Verdict, VerificationResult
from tessera_core.assurance import verify_structural_results


class TrussVerifier:
    verifier_id = "tessera.truss-independent-reconciliation"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            result = verify_structural_results(
                output["solver_result"],
                output["reference_result"],
                displacement_tolerance_m=output["tolerances"]["displacement_m"],
                reaction_tolerance_N=output["tolerances"]["reaction_N"],
                axial_force_tolerance_N=output["tolerances"]["axial_force_N"],
            )
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN,
                verifier_id=self.verifier_id,
                reason=f"Required structural verification input is invalid: {type(exc).__name__}: {exc}",
                evidence={"task_input_hash": task.input_hash},
            )
        verdict = Verdict.PASS if result["status"] == "VERIFICATION_PASSED" else Verdict.FAIL
        return VerificationResult(
            verdict=verdict,
            verifier_id=self.verifier_id,
            reason=(
                "Independent OpenSeesPy/direct-stiffness reconciliation passed."
                if verdict is Verdict.PASS
                else "Independent structural result reconciliation failed."
            ),
            evidence=result,
        )
