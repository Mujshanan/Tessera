"""Independent CAL verifier for pointwise candidate-phi reconciliation."""
from __future__ import annotations

import json
from typing import Any, Mapping

from cal import TaskSpec, Verdict, VerificationResult
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.aci318_phi_evidence import (
    ACI318PhiCloudEvidence, verify_pointwise_phi_candidate,
)
from tessera_core.aci318_design_phi import (
    ACI318CloudDesignPhiResult, ACI318PointDesignPhiInput,
)
from tessera_core.aci318_interaction import ACI318NominalInteractionCloud
from tessera_core.rc_column import RCColumnDesignInput


class ACI318PointwisePhiVerifier:
    """Rebuild the candidate evidence from admitted inputs and production values."""

    verifier_id = "tessera.rc-column.pointwise-phi-independent-parity"
    verifier_sha256 = ""

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        scope = "INDEPENDENT_POINTWISE_CANDIDATE_PHI_PARITY"
        try:
            inputs = task.inputs
            design = RCColumnDesignInput.model_validate_json(json.dumps(inputs["design"], allow_nan=False))
            parameters = ACI318SectionParameters.model_validate_json(json.dumps(inputs["parameters"], allow_nan=False))
            cloud = ACI318NominalInteractionCloud.model_validate_json(json.dumps(inputs["nominal_cloud"], allow_nan=False))
            assumptions = ACI318PointDesignPhiInput.model_validate_json(json.dumps(inputs["phi_assumptions"], allow_nan=False))
            production = ACI318CloudDesignPhiResult.model_validate_json(json.dumps(inputs["production_phi"], allow_nan=False))
            supplied = ACI318PhiCloudEvidence.model_validate_json(json.dumps(output["phi_evidence"], allow_nan=False))
            absolute = float(inputs["absolute_tolerance"])
            relative = float(inputs["relative_tolerance"])
            expected = verify_pointwise_phi_candidate(
                design, parameters=parameters, cloud=cloud,
                assumptions=assumptions, production=production,
                absolute_tolerance=absolute, relative_tolerance=relative,
            )
            same = supplied.model_dump(mode="json") == expected.model_dump(mode="json")
            passed = same and expected.verification_status == "PASS"
            return VerificationResult(
                verdict=Verdict.PASS if passed else Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason=("Independent pointwise candidate-phi evidence reproduced."
                        if passed else "Pointwise candidate-phi evidence did not reproduce."),
                evidence={
                    "verification_scope": scope,
                    "evidence_sha256": expected.evidence_sha256,
                    "point_count": expected.point_count,
                    "balanced_direction_count": expected.balanced_direction_count,
                    "candidate_status": expected.calculation_status,
                    "source_review_status": expected.source_review_status,
                    "aci_code_compliance": "NOT_ASSESSED",
                    "engineer_approval": "REQUIRED",
                },
            )
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN, verifier_id=self.verifier_id,
                reason=f"Pointwise candidate-phi verification rejected input: {type(exc).__name__}: {exc}",
                evidence={"verification_scope": scope, "aci_code_compliance": "NOT_ASSESSED"},
            )
