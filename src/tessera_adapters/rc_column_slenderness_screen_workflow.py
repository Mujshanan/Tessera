"""CAL-admitted execution of the bounded axis-specific slenderness screen."""
from __future__ import annotations
from typing import Any
from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate, _SLENDERNESS_OPERATION, _SLENDERNESS_VERIFIER
from tessera_core.rc_column_slenderness_screen import AxisSlendernessInput, evaluate_axis_slenderness

def run_rc_column_slenderness_screen_workflow(*, gate: CALRCColumnNominalGate,
    project_id: str, revision_id: str, run_id: str,
    axis_input: AxisSlendernessInput | dict[str, Any]) -> dict[str, Any]:
    try:
        value = axis_input if isinstance(axis_input, AxisSlendernessInput) else AxisSlendernessInput.model_validate(axis_input)
        result = evaluate_axis_slenderness(value)
    except (TypeError, ValueError) as exc:
        return {"workflow_status":"ABSTAINED","cal":{"cal_verdict":"ABSTAIN","cal_closure_valid":False},
                "engineering_screen_status":"ABSTAIN","reason":f"{type(exc).__name__}: {exc}",
                "aci_code_compliance":"NOT_ASSESSED","design_release":"BLOCKED"}
    admission = gate.admit(project_id=project_id, revision_id=revision_id, run_id=run_id,
        design={"axis":value.axis}, parameters={}, grid={}, operation=_SLENDERNESS_OPERATION,
        verifier_id=_SLENDERNESS_VERIFIER, task_suffix="rc-column-slenderness-screen",
        extra_inputs={"axis_input":value.model_dump(mode="json")})
    if admission.get("status") != "ADMITTED":
        return {"workflow_status":"ABSTAINED","admission":admission,
                "cal":{"cal_verdict":"ABSTAIN","cal_closure_valid":False},
                "engineering_screen_status":"ABSTAIN","aci_code_compliance":"NOT_ASSESSED",
                "design_release":"BLOCKED"}
    cal_result = gate.verify(admission=admission,result_payload={"screen_result":result.model_dump(mode="json")})
    parity_passed = cal_result.get("cal_verdict") == "PASS" and cal_result.get("cal_closure_valid") is True
    return {"workflow_status":"VERIFIED_SCREEN_PARITY" if parity_passed else "ABSTAINED",
            "screen_result":result.model_dump(mode="json"),"engineering_screen_status":result.status,
            "admission":admission,"cal":cal_result,"aci_code_compliance":"NOT_ASSESSED",
            "aci_rule_source_review":"NOT_CONFIRMED","design_release":"BLOCKED"}
