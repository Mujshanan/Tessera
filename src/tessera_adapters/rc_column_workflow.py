"""End-to-end RC-column nominal-cloud workflow under CAL admission and verification.

This workflow produces bounded numerical-parity evidence only. It is not an
ACI design check and cannot authorize design release.
"""
from __future__ import annotations

import json
from typing import Any

from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
from tessera_core.aci318_evidence import verify_nominal_interaction_cloud
from tessera_core.aci318_interaction import ACI318NominalInteractionGrid
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.rc_column import RCColumnDesignInput
from tessera_core.rc_column_precheck import (
    RCColumnPrecheckEvidence,
    evaluate_rc_column_precheck,
)
from tessera_core.rc_column_precheck_verifier import (
    independently_recompute_rc_column_precheck,
)
from tessera_core.rc_column_slenderness import (
    RCColumnEffectiveLengthEvidence,
    evaluate_rc_column_geometric_slenderness,
)
from tessera_core.rc_column_slenderness_verifier import (
    independently_verify_rc_column_geometric_slenderness,
)


def run_rc_column_nominal_workflow(
    *,
    gate: CALRCColumnNominalGate,
    project_id: str,
    revision_id: str,
    run_id: str,
    design: RCColumnDesignInput,
    parameters: ACI318SectionParameters,
    grid: ACI318NominalInteractionGrid,
    precheck_evidence: RCColumnPrecheckEvidence | dict[str, Any] | None = None,
    effective_length_evidence: RCColumnEffectiveLengthEvidence | dict[str, Any] | None = None,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-9,
) -> dict[str, Any]:
    """Precheck, admit, calculate, independently compare, and close one CAL run.

    Precheck references and axis-specific effective-length evidence are
    mandatory. Both production calculations are independently recomputed
    before admission. Geometric slenderness remains a ratio-only metric: it
    does not classify the member or assess second-order requirements.
    """
    if precheck_evidence is None or effective_length_evidence is None:
        return {
            "workflow_status": "ABSTAINED",
            "precheck_status": "MISSING_EVIDENCE_REFERENCES",
            "slenderness_status": "MISSING_AXIS_SPECIFIC_EFFECTIVE_LENGTH_EVIDENCE",
            "cal": {"cal_verdict": "ABSTAIN", "cal_closure_valid": False,
                    "cal_reason": "CC-001 precheck and axis-specific effective-length evidence are required"},
            "calculation_status": "NOT_EXECUTED",
            "aci_code_compliance": "NOT_ASSESSED",
            "design_release": "BLOCKED",
            "engineer_approval": "REQUIRED",
        }

    try:
        precheck = evaluate_rc_column_precheck(design, precheck_evidence)
        reference = independently_recompute_rc_column_precheck(
            design.model_dump(mode="json"), precheck.model_dump(mode="json"),
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        lengths = (effective_length_evidence
                   if isinstance(effective_length_evidence, RCColumnEffectiveLengthEvidence)
                   else RCColumnEffectiveLengthEvidence.model_validate_json(
                       json.dumps(effective_length_evidence, allow_nan=False)
                   ))
        slenderness = evaluate_rc_column_geometric_slenderness(design, lengths)
        slenderness_reference = independently_verify_rc_column_geometric_slenderness(
            design.model_dump(mode="json"), lengths.model_dump(mode="json"),
            slenderness.model_dump(mode="json"),
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
    except Exception as exc:
        return {
            "workflow_status": "ABSTAINED",
            "precheck_status": "INVALID_OR_UNVERIFIABLE",
            "precheck_error": f"{type(exc).__name__}: {exc}",
            "cal": {"cal_verdict": "ABSTAIN", "cal_closure_valid": False},
            "calculation_status": "NOT_EXECUTED",
            "aci_code_compliance": "NOT_ASSESSED",
            "design_release": "BLOCKED",
            "engineer_approval": "REQUIRED",
        }

    if (precheck.summary.verdict != "PASS" or not reference["verified"]
            or not slenderness_reference["verified"]):
        return {
            "workflow_status": "ABSTAINED",
            "precheck_status": "BLOCKED",
            "precheck": precheck.model_dump(mode="json"),
            "precheck_reference": reference,
            "slenderness": slenderness.model_dump(mode="json"),
            "slenderness_reference": slenderness_reference,
            "cal": {"cal_verdict": "ABSTAIN", "cal_closure_valid": False,
                    "cal_reason": "CC-001 input-readiness precheck did not pass"},
            "calculation_status": "NOT_EXECUTED",
            "aci_code_compliance": "NOT_ASSESSED",
            "design_release": "BLOCKED",
            "engineer_approval": "REQUIRED",
        }

    admission = gate.admit(
        project_id=project_id,
        revision_id=revision_id,
        run_id=run_id,
        design=design.model_dump(mode="json"),
        parameters=parameters.model_dump(mode="json"),
        grid=grid.model_dump(mode="json"),
        extra_inputs={
            "precheck_result": precheck.model_dump(mode="json"),
            "precheck_reference": reference,
            "effective_length_evidence": lengths.model_dump(mode="json"),
            "geometric_slenderness": slenderness.model_dump(mode="json"),
            "geometric_slenderness_reference": slenderness_reference,
        },
        absolute_tolerance=absolute_tolerance,
        relative_tolerance=relative_tolerance,
    )
    if admission.get("status") != "ADMITTED":
        return {
            "workflow_status": "ABSTAINED",
            "admission": admission,
            "precheck": precheck.model_dump(mode="json"),
            "precheck_reference": reference,
            "slenderness": slenderness.model_dump(mode="json"),
            "slenderness_reference": slenderness_reference,
            "cal": {
                "cal_verdict": admission.get("cal_verdict", "ABSTAIN"),
                "cal_reason": admission.get("cal_reason", "CAL admission did not succeed"),
                "cal_closure_valid": False,
            },
            "calculation_status": "NOT_EXECUTED",
            "aci_code_compliance": "NOT_ASSESSED",
            "design_release": "BLOCKED",
            "engineer_approval": "REQUIRED",
        }

    try:
        cloud, evidence = verify_nominal_interaction_cloud(
            design,
            parameters=parameters,
            grid=grid,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
    except Exception as exc:
        # Close the admitted run as a failed external execution; do not leave
        # an apparently successful solver dispatch without a CAL result.
        cal_result = gate.verify(
            admission=admission,
            nominal_cloud={},
            solver_succeeded=False,
        )
        return {
            "workflow_status": "FAILED",
            "admission": admission,
            "precheck": precheck.model_dump(mode="json"),
            "precheck_reference": reference,
            "slenderness": slenderness.model_dump(mode="json"),
            "slenderness_reference": slenderness_reference,
            "cal": cal_result,
            "calculation_error": f"{type(exc).__name__}: {exc}",
            "calculation_status": "CALCULATION_FAILED",
            "aci_code_compliance": "NOT_ASSESSED",
            "design_release": "BLOCKED",
            "engineer_approval": "REQUIRED",
        }

    cal_result = gate.verify(
        admission=admission,
        nominal_cloud=cloud.model_dump(mode="json"),
        solver_succeeded=True,
    )
    verdict = cal_result.get("cal_verdict", "ABSTAIN")
    workflow_status = {
        "PASS": "VERIFIED_NOMINAL_PARITY",
        "FAIL": "VERIFICATION_FAILED",
        "ABSTAIN": "ABSTAINED",
    }.get(verdict, "ABSTAINED")
    return {
        "workflow_status": workflow_status,
        "admission": admission,
        "precheck": precheck.model_dump(mode="json"),
        "precheck_reference": reference,
        "slenderness": slenderness.model_dump(mode="json"),
        "slenderness_reference": slenderness_reference,
        "nominal_cloud": cloud.model_dump(mode="json"),
        "nominal_evidence": evidence.model_dump(mode="json"),
        "cal": cal_result,
        "calculation_status": evidence.calculation_status,
        "aci_code_compliance": "NOT_ASSESSED",
        "design_release": "BLOCKED_NOT_CODE_APPROVED",
        "engineer_approval": "REQUIRED",
    }



def run_rc_column_phi_cal_workflow(
    *,
    gate: CALRCColumnNominalGate,
    project_id: str,
    revision_id: str,
    run_id: str,
    design: RCColumnDesignInput,
    parameters: ACI318SectionParameters,
    nominal_cloud,
    phi_assumptions,
    production_phi,
    absolute_tolerance: float = 1e-10,
    relative_tolerance: float = 1e-10,
) -> dict[str, Any]:
    """Run a separately admitted CAL obligation for pointwise candidate-phi parity."""
    from tessera_core.aci318_design_phi import (
        ACI318CloudDesignPhiResult, ACI318PointDesignPhiInput,
    )
    from tessera_core.aci318_interaction import ACI318NominalInteractionCloud
    from tessera_core.aci318_phi_evidence import verify_pointwise_phi_candidate

    cloud = (nominal_cloud if isinstance(nominal_cloud, ACI318NominalInteractionCloud)
             else ACI318NominalInteractionCloud.model_validate(nominal_cloud))
    assumptions = (phi_assumptions if isinstance(phi_assumptions, ACI318PointDesignPhiInput)
                   else ACI318PointDesignPhiInput.model_validate(phi_assumptions))
    production = (production_phi if isinstance(production_phi, ACI318CloudDesignPhiResult)
                  else ACI318CloudDesignPhiResult.model_validate(production_phi))
    design_payload = design.model_dump(mode="json")
    parameter_payload = parameters.model_dump(mode="json")
    cloud_payload = cloud.model_dump(mode="json")
    assumptions_payload = assumptions.model_dump(mode="json")
    production_payload = production.model_dump(mode="json")

    admission = gate.admit(
        project_id=project_id, revision_id=revision_id, run_id=run_id,
        design=design_payload, parameters=parameter_payload, grid={},
        absolute_tolerance=absolute_tolerance, relative_tolerance=relative_tolerance,
        operation="rc_column.pointwise_phi.reconcile",
        verifier_id="tessera.rc-column.pointwise-phi-independent-parity",
        task_suffix="rc-column-pointwise-phi",
        extra_inputs={
            "nominal_cloud": cloud_payload,
            "phi_assumptions": assumptions_payload,
            "production_phi": production_payload,
        },
    )
    if admission.get("status") != "ADMITTED":
        return {
            "workflow_status": "ABSTAINED", "admission": admission,
            "cal": {"cal_verdict": "ABSTAIN", "cal_closure_valid": False},
            "calculation_status": "NOT_EXECUTED",
            "aci_code_compliance": "NOT_ASSESSED", "engineer_approval": "REQUIRED",
        }

    try:
        evidence = verify_pointwise_phi_candidate(
            design, parameters=parameters, cloud=cloud, assumptions=assumptions,
            production=production, absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        cal_result = gate.verify(
            admission=admission, solver_succeeded=True,
            result_payload={"phi_evidence": evidence.model_dump(mode="json")},
        )
    except Exception as exc:
        cal_result = gate.verify(
            admission=admission, solver_succeeded=False,
            result_payload={"phi_evidence": {}},
        )
        return {
            "workflow_status": "FAILED", "admission": admission, "cal": cal_result,
            "calculation_error": f"{type(exc).__name__}: {exc}",
            "calculation_status": "CANDIDATE_NOT_CODE_APPROVED",
            "aci_code_compliance": "NOT_ASSESSED", "engineer_approval": "REQUIRED",
        }

    verdict = cal_result.get("cal_verdict", "ABSTAIN")
    return {
        "workflow_status": {
            "PASS": "VERIFIED_POINTWISE_PHI_PARITY",
            "FAIL": "VERIFICATION_FAILED", "ABSTAIN": "ABSTAINED",
        }.get(verdict, "ABSTAINED"),
        "admission": admission, "phi_evidence": evidence.model_dump(mode="json"),
        "cal": cal_result, "calculation_status": "CANDIDATE_NOT_CODE_APPROVED",
        "aci_code_compliance": "NOT_ASSESSED", "design_release": "BLOCKED_NOT_CODE_APPROVED",
        "engineer_approval": "REQUIRED",
    }
