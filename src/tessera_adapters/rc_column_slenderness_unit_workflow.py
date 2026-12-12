"""CAL-admitted unit normalization for the column slenderness input boundary."""
from __future__ import annotations
from typing import Any
from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
from tessera_core.rc_column_slenderness_units import AxisUnitTaggedInput, normalize_axis_input

def run_slenderness_unit_boundary_workflow(*, gate: CALRCColumnNominalGate,
    project_id: str, revision_id: str, run_id: str,
    axis_input: AxisUnitTaggedInput | dict[str, Any]) -> dict[str, Any]:
    try:
        tagged = axis_input if isinstance(axis_input, AxisUnitTaggedInput) else AxisUnitTaggedInput.model_validate(axis_input)
        normalized = normalize_axis_input(tagged)
    except (TypeError, ValueError) as exc:
        return {"workflow_status":"ABSTAINED","cal":{"cal_verdict":"ABSTAIN","cal_closure_valid":False},
                "reason":f"{type(exc).__name__}: {exc}","aci_code_compliance":"NOT_ASSESSED"}
    admission = gate.admit(
        project_id=project_id, revision_id=revision_id, run_id=run_id,
        design={"axis":tagged.axis}, parameters={}, grid={},
        operation="rc_column.slenderness.unit_boundary.reconcile",
        verifier_id="tessera.rc-column.slenderness-unit-boundary",
        task_suffix="rc-column-slenderness-unit-boundary",
        extra_inputs={"axis_input":tagged.model_dump(mode="json")},
    )
    if admission.get("status") != "ADMITTED":
        return {"workflow_status":"ABSTAINED","admission":admission,
                "cal":{"cal_verdict":"ABSTAIN","cal_closure_valid":False},
                "aci_code_compliance":"NOT_ASSESSED"}
    result = gate.verify(admission=admission, result_payload={"normalized_axis_input":normalized})
    return {"workflow_status":"VERIFIED_UNIT_NORMALIZATION" if result["cal_verdict"]=="PASS" else "ABSTAINED",
            "normalized_axis_input":normalized,"admission":admission,"cal":result,
            "aci_code_compliance":"NOT_ASSESSED","design_release":"BLOCKED"}
