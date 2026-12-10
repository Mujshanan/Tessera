import json
from pathlib import Path

import pytest

from cal import AuthorizationGrant, AuthorizationService
from tessera_adapters.cal_engine import CALStructuralGate
from tessera_ifc.governed_execution import execute_ifc_ir_with_cal
from tessera_core.structural_ir import StructuralIR


FIXTURE = Path(__file__).parent / "fixtures" / "three_member_truss.ir.json"


def approved_fixture_ir():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # The normalized benchmark fixture is deliberately adjusted to an explicit
    # planar truss support model. Approval state is set for the test only; CAL
    # still requires a separate host authorization grant.
    data["supports"][0]["restrained_dofs"] = [True, True, True, False, False, False]
    data["supports"][1]["restrained_dofs"] = [False, True, True, False, False, False]
    data["supports"].append({
        "id": "SUP3",
        "node_id": "N3",
        "restrained_dofs": [False, False, True, False, False, False],
        "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["SUP3"]},
    })
    data["assurance"] = {
        "interpretation_status": "REVIEWED",
        "validation_status": "VALIDATED",
        "engineering_approval": "NOT_APPROVED",
    }
    return StructuralIR.model_validate(data)


def verify_approval(**context):
    # Test-only verifier stub. Production must connect this interface to the
    # authenticated engineer-approval service and verify its signature/identity.
    return {
        "valid": True,
        "approval_id": "TEST-APPROVAL-001",
        "approver_id": "test-engineer",
        **context,
    }


def make_gate(path, *, authorized=True):
    principal = "tessera-ifc-ir-runtime"
    grants = {}
    if authorized:
        grants[principal] = AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"structural.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    return CALStructuralGate(
        path,
        authorization_service=AuthorizationService(grants),
        principal_id=principal,
    )


def test_ifc_ir_cal_admits_before_solver_and_closes_evidence(tmp_path):
    ir = approved_fixture_ir()
    gate = make_gate(tmp_path / "ifc-ir-cal.sqlite")
    try:
        result = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-001", run_id="IFC-RUN-001",
            approval_verifier=verify_approval,
        )
        assert result["cal_verdict"] == "PASS", result
        assert result["cal_ledger_valid"] is True
        assert result["cal_closure_valid"] is True
        assert result["solver_dispatched"] is True
        assert result["source_ifc_sha256"] == ir.source.file_sha256
        assert result["structural_ir_hash"] == ir.structural_ir_hash()
        assert result["execution_authorization_status"] == "AUTHENTICATED"
        assert result["approval_status"] == "AWAITING_ENGINEER"
        assert result["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    finally:
        gate.close()


def test_cal_authorization_denial_prevents_solver_dispatch(tmp_path):
    gate = make_gate(tmp_path / "ifc-ir-denied.sqlite", authorized=False)
    try:
        result = execute_ifc_ir_with_cal(
            approved_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-DENIED",
            approval_verifier=verify_approval,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
        assert result["release_status"] == "BLOCKED"
    finally:
        gate.close()


def test_missing_cal_gate_fails_closed(tmp_path):
    result = execute_ifc_ir_with_cal(
        approved_fixture_ir(), cal_gate=None,
        revision_id="IFC-REV-001", run_id="IFC-RUN-NO-CAL",
    )
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["solver_dispatched"] is False


def test_unvalidated_ir_is_not_admitted(tmp_path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["assurance"] = {
        "interpretation_status": "PROPOSED",
        "validation_status": "NOT_VALIDATED",
        "engineering_approval": "NOT_APPROVED",
    }
    ir = StructuralIR.model_validate(data)
    gate = make_gate(tmp_path / "ifc-ir-unvalidated.sqlite")
    try:
        result = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-001",
            run_id="IFC-RUN-UNVALIDATED", approval_verifier=verify_approval,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
    finally:
        gate.close()


def test_changed_source_or_ir_changes_analysis_binding(tmp_path):
    ir = approved_fixture_ir()
    gate = make_gate(tmp_path / "ifc-ir-revision.sqlite")
    try:
        first = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-001", run_id="IFC-RUN-REV-A",
            approval_verifier=verify_approval,
        )
        changed_data = ir.model_dump(mode="json", by_alias=True)
        changed_data["source"]["file_sha256"] = "f" * 64
        changed = StructuralIR.model_validate(changed_data)
        second = execute_ifc_ir_with_cal(
            changed, cal_gate=gate, revision_id="IFC-REV-002", run_id="IFC-RUN-REV-B",
            approval_verifier=verify_approval,
        )
        assert first["cal_verdict"] == second["cal_verdict"] == "PASS"
        assert first["analysis_input_hash"] != second["analysis_input_hash"]
        assert first["structural_ir_hash"] != second["structural_ir_hash"]
    finally:
        gate.close()


def test_missing_approval_verifier_fails_closed_before_solver_dispatch(tmp_path):
    gate = make_gate(tmp_path / "ifc-ir-no-approval-verifier.sqlite")
    try:
        result = execute_ifc_ir_with_cal(
            approved_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-NO-APPROVAL-VERIFIER",
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
        assert result["cal_reason"] == "AUTHENTICATED_ENGINEER_APPROVAL_VERIFIER_REQUIRED"
    finally:
        gate.close()


def test_cal_verification_exception_does_not_hide_solver_dispatch(tmp_path):
    base_gate = make_gate(tmp_path / "ifc-ir-verify-error.sqlite")

    class VerificationFailureGate:
        def admit(self, **kwargs):
            return base_gate.admit(**kwargs)

        def verify(self, **kwargs):
            raise RuntimeError("simulated verification transport failure")

    try:
        result = execute_ifc_ir_with_cal(
            approved_fixture_ir(), cal_gate=VerificationFailureGate(),
            revision_id="IFC-REV-001", run_id="IFC-RUN-VERIFY-ERROR",
            approval_verifier=verify_approval,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is True
        assert result["solver_succeeded"] is True
        assert result["cal_closure_valid"] is False
        assert result["release_status"] == "BLOCKED"
    finally:
        base_gate.close()
