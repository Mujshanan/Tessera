"""End-to-end RC-column nominal-cloud workflow under CAL admission and verification.

This workflow produces bounded numerical-parity evidence only. It is not an
ACI design check and cannot authorize design release.
"""
from __future__ import annotations

from typing import Any

from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
from tessera_core.aci318_evidence import verify_nominal_interaction_cloud
from tessera_core.aci318_interaction import ACI318NominalInteractionGrid
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.rc_column import RCColumnDesignInput


def run_rc_column_nominal_workflow(
    *,
    gate: CALRCColumnNominalGate,
    project_id: str,
    revision_id: str,
    run_id: str,
    design: RCColumnDesignInput,
    parameters: ACI318SectionParameters,
    grid: ACI318NominalInteractionGrid,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-9,
) -> dict[str, Any]:
    """Admit, calculate, independently compare, and close one RC-column CAL run."""
    admission = gate.admit(
        project_id=project_id,
        revision_id=revision_id,
        run_id=run_id,
        design=design.model_dump(mode="json"),
        parameters=parameters.model_dump(mode="json"),
        grid=grid.model_dump(mode="json"),
        absolute_tolerance=absolute_tolerance,
        relative_tolerance=relative_tolerance,
    )
    if admission.get("status") != "ADMITTED":
        return {
            "workflow_status": "ABSTAINED",
            "admission": admission,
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
        "nominal_cloud": cloud.model_dump(mode="json"),
        "nominal_evidence": evidence.model_dump(mode="json"),
        "cal": cal_result,
        "calculation_status": evidence.calculation_status,
        "aci_code_compliance": "NOT_ASSESSED",
        "design_release": "BLOCKED_NOT_CODE_APPROVED",
        "engineer_approval": "REQUIRED",
    }
