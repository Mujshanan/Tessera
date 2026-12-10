import json
from pathlib import Path

import pytest

from cal import AuthorizationGrant, AuthorizationService
from tessera_adapters.cal_engine import CALStructuralGate
from tessera_ifc.governed_execution import execute_ifc_ir_with_cal
from tessera_core.structural_ir import StructuralIR


FIXTURE = Path(__file__).parent / "fixtures" / "three_member_truss.ir.json"


def validated_fixture_ir():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # The benchmark fixture is adjusted to an explicit planar truss support
    # model. Execution authorization is separate from engineer release approval.
    data["supports"][0]["restrained_dofs"] = [True, True, True, False, False, False]
    data["supports"][0]["provenance"] = {
        "state": "SOURCE_EXPLICIT", "source_entities": ["IFC-SUP1"]
    }
    data["supports"][1]["restrained_dofs"] = [False, True, True, False, False, False]
    data["supports"][1]["provenance"] = {
        "state": "SOURCE_EXPLICIT", "source_entities": ["IFC-SUP2"]
    }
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


def verify_execution_authorization(**context):
    # Test-only verifier stub. Production must connect this interface to a
    # trusted host execution-authorization service and verify identity/scope.
    return {
        "valid": True,
        "authorization_id": "TEST-APPROVAL-001",
        "principal_id": "test-engineer",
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
    ir = validated_fixture_ir()
    gate = make_gate(tmp_path / "ifc-ir-cal.sqlite")
    try:
        result = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-001", run_id="IFC-RUN-001",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "PASS", result
        assert result["cal_ledger_valid"] is True
        assert result["cal_closure_valid"] is True
        assert result["solver_dispatched"] is True
        assert result["source_ifc_sha256"] == ir.source.file_sha256
        assert result["structural_ir_hash"] == ir.structural_ir_hash()
        assert result["execution_authorization_status"] == "AUTHENTICATED"
        assert result["execution_authorization"]["pre_authorization_input_hash"]
        assert result["execution_authorization"]["implementation_hashes_hash"]
        assert result["execution_authorization"]["runtime_environment_hash"]
        assert result["runtime_environment_hash"]
        assert result["runtime_environment"]["python_implementation"]
        assert result["runtime_environment"]["python_version"]
        assert "openseespy" in result["runtime_environment"]["distributions"]
        assert {
            "cal_sidecar_client", "cal_sidecar_host", "cal_verifier",
            "cal_policy", "cal_configuration", "oidc_authorization",
            "execution_authorization_broker",
        }.issubset(result["implementation_hashes"])
        assert result["approval_status"] == "AWAITING_ENGINEER"
        assert result["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    finally:
        gate.close()


def test_cal_authorization_denial_prevents_solver_dispatch(tmp_path):
    gate = make_gate(tmp_path / "ifc-ir-denied.sqlite", authorized=False)
    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-DENIED",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
        assert result["release_status"] == "BLOCKED"
    finally:
        gate.close()


def test_missing_cal_gate_fails_closed(tmp_path):
    result = execute_ifc_ir_with_cal(
        validated_fixture_ir(), cal_gate=None,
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
            run_id="IFC-RUN-UNVALIDATED", execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
    finally:
        gate.close()


def test_changed_source_or_ir_changes_analysis_binding(tmp_path):
    ir = validated_fixture_ir()
    gate = make_gate(tmp_path / "ifc-ir-revision.sqlite")
    try:
        first = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-001", run_id="IFC-RUN-REV-A",
            execution_authorization_verifier=verify_execution_authorization,
        )
        changed_data = ir.model_dump(mode="json", by_alias=True)
        changed_data["source"]["file_sha256"] = "f" * 64
        changed = StructuralIR.model_validate(changed_data)
        second = execute_ifc_ir_with_cal(
            changed, cal_gate=gate, revision_id="IFC-REV-002", run_id="IFC-RUN-REV-B",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert first["cal_verdict"] == second["cal_verdict"] == "PASS"
        assert first["analysis_input_hash"] != second["analysis_input_hash"]
        assert first["structural_ir_hash"] != second["structural_ir_hash"]
    finally:
        gate.close()


def test_missing_execution_authorization_verifier_fails_closed_before_solver_dispatch(tmp_path):
    gate = make_gate(tmp_path / "ifc-ir-no-approval-verifier.sqlite")
    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-NO-APPROVAL-VERIFIER",
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
        assert result["cal_reason"] == "EXECUTION_AUTHORIZATION_VERIFIER_REQUIRED"
    finally:
        gate.close()


def test_cal_verification_exception_does_not_hide_solver_dispatch(tmp_path):
    base_gate = make_gate(tmp_path / "ifc-ir-verify-error.sqlite")

    class VerificationFailureGate:
        def admit(self, **kwargs):
            return base_gate.admit(**kwargs)

        def claim_dispatch(self, **kwargs):
            return base_gate.claim_dispatch(**kwargs)

        def verify(self, **kwargs):
            raise RuntimeError("simulated verification transport failure")

    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=VerificationFailureGate(),
            revision_id="IFC-REV-001", run_id="IFC-RUN-VERIFY-ERROR",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is True
        assert result["solver_succeeded"] is True
        assert result["cal_closure_valid"] is False
        assert result["release_status"] == "BLOCKED"
    finally:
        base_gate.close()


def test_ir_approval_assertion_does_not_authorize_release(tmp_path):
    data = validated_fixture_ir().model_dump(mode="json", by_alias=True)
    data["assurance"]["engineering_approval"] = "APPROVED"
    ir = StructuralIR.model_validate(data)
    gate = make_gate(tmp_path / "ifc-ir-approval-assertion.sqlite")
    try:
        result = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-001",
            run_id="IFC-RUN-ASSERTED-APPROVAL",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "PASS"
        assert result["solver_dispatched"] is True
        assert result["approval_status"] == "UNAUTHENTICATED_ASSERTION"
        assert result["release_status"] == "BLOCKED"
    finally:
        gate.close()


def test_execution_authorization_must_bind_exact_input_and_implementation(tmp_path):
    gate = make_gate(tmp_path / "ifc-ir-auth-binding.sqlite")

    def mismatched_authorization(**context):
        return {
            "valid": True,
            "authorization_id": "TEST-AUTHORIZATION-BAD",
            "principal_id": "test-engineer",
            **context,
            "pre_authorization_input_hash": "0" * 64,
        }

    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-AUTH-BINDING",
            execution_authorization_verifier=mismatched_authorization,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
        assert result["cal_reason"] == "EXECUTION_AUTHORIZATION_BINDING_MISMATCH"
    finally:
        gate.close()



def test_duplicate_run_id_is_rejected_before_second_solver_dispatch(tmp_path):
    ir = validated_fixture_ir()
    gate = make_gate(tmp_path / "ifc-ir-replay.sqlite")
    try:
        first = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-REPLAY", run_id="IFC-RUN-REPLAY",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert first["cal_verdict"] == "PASS", first
        assert first["dispatch_claim_id"]

        replay = execute_ifc_ir_with_cal(
            ir, cal_gate=gate, revision_id="IFC-REV-REPLAY", run_id="IFC-RUN-REPLAY",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert replay["cal_verdict"] == "ABSTAIN"
        assert replay["solver_dispatched"] is False
        assert replay["cal_reason"] == "RUN_ID_REPLAY_BLOCKED"
        assert replay["release_status"] == "BLOCKED"
    finally:
        gate.close()


def test_unavailable_cal_sidecar_prevents_solver_dispatch(tmp_path, monkeypatch):
    gate = make_gate(tmp_path / "ifc-ir-sidecar-unavailable.sqlite")

    def unavailable(*args, **kwargs):
        raise OSError("simulated sidecar launch failure")

    monkeypatch.setattr("tessera_adapters.cal_engine.subprocess.run", unavailable)
    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-SIDECAR-OFFLINE",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is False
        assert result["release_status"] == "BLOCKED"
    finally:
        gate.close()


def test_malformed_cal_admission_response_prevents_solver_dispatch():
    class MalformedAdmissionGate:
        def admit(self, **kwargs):
            return {
                "status": "ADMITTED",
                "cal_verdict": "ADMIT",
                "run_id": kwargs["run_id"],
                "cal_task_id": (
                    f'{kwargs["project_id"]}:{kwargs["revision_id"]}:'
                    f'{kwargs["run_id"]}:structural-reconciliation'
                ),
                # Missing admission ID and binding hash are intentional.
            }

        def verify(self, **kwargs):
            raise AssertionError("verification must not run after malformed admission")

    result = execute_ifc_ir_with_cal(
        validated_fixture_ir(), cal_gate=MalformedAdmissionGate(),
        revision_id="IFC-REV-001", run_id="IFC-RUN-MALFORMED-ADMISSION",
        execution_authorization_verifier=verify_execution_authorization,
    )
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_reason"] == "CAL_ADMISSION_BINDING_MISMATCH"
    assert result["solver_dispatched"] is False
    assert result["release_status"] == "BLOCKED"


def test_solver_failure_is_reported_and_never_releases(tmp_path, monkeypatch):
    gate = make_gate(tmp_path / "ifc-ir-solver-failure.sqlite")

    def solver_failure(*args, **kwargs):
        raise RuntimeError("simulated OpenSeesPy failure")

    monkeypatch.setattr("tessera_ifc.governed_execution.run_opensees", solver_failure)
    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-001", run_id="IFC-RUN-SOLVER-FAILURE",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] != "PASS"
        assert result["solver_dispatched"] is True
        assert result["solver_succeeded"] is False
        assert "simulated OpenSeesPy failure" in result["solver_error"]
        assert result["release_status"] == "BLOCKED"
    finally:
        gate.close()


def test_pass_without_valid_ledger_closure_is_not_accepted(tmp_path):
    base_gate = make_gate(tmp_path / "ifc-ir-invalid-closure.sqlite")

    class InvalidClosureGate:
        def admit(self, **kwargs):
            return {
                "status": "ADMITTED",
                "cal_verdict": "ADMIT",
                "run_id": kwargs["run_id"],
                "cal_task_id": (
                    f'{kwargs["project_id"]}:{kwargs["revision_id"]}:'
                    f'{kwargs["run_id"]}:structural-reconciliation'
                ),
                "cal_admission_id": "TEST-ADMISSION",
                "cal_binding_hash": "a" * 64,
            }

        def claim_dispatch(self, **kwargs):
            return base_gate.claim_dispatch(**kwargs)

        def verify(self, **kwargs):
            return {
                "status": "VERIFICATION_PASSED",
                "cal_verdict": "PASS",
                "cal_closure_valid": False,
                "cal_ledger_valid": False,
            }

    try:
        result = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=InvalidClosureGate(),
            revision_id="IFC-REV-001", run_id="IFC-RUN-INVALID-CLOSURE",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["solver_dispatched"] is True
        assert result["release_status"] == "BLOCKED"
    finally:
        base_gate.close()


def test_dispatch_guard_is_persistent_across_gate_instances(tmp_path):
    ledger_path = tmp_path / "ifc-ir-persistent-guard.sqlite"
    first_gate = make_gate(ledger_path)
    admission = {"cal_admission_id": "CAL-ADMISSION-001", "cal_binding_hash": "a" * 64}
    try:
        first = first_gate.claim_dispatch(
            project_id="PROJECT-1", revision_id="REV-1", run_id="RUN-1",
            model_fingerprint="MODEL-1", admission=admission,
        )
        assert first["claimed"] is True
        assert first["claim_id"]
    finally:
        first_gate.close()

    second_gate = make_gate(ledger_path)
    try:
        replay = second_gate.claim_dispatch(
            project_id="PROJECT-1", revision_id="REV-1", run_id="RUN-1",
            model_fingerprint="MODEL-1", admission=admission,
        )
        assert replay["claimed"] is False
        assert replay["reason"] == "RUN_ID_REPLAY_BLOCKED"

        changed_binding = second_gate.claim_dispatch(
            project_id="PROJECT-1", revision_id="REV-1", run_id="RUN-1",
            model_fingerprint="MODEL-CHANGED", admission=admission,
        )
        assert changed_binding["claimed"] is False
        assert changed_binding["reason"] == "RUN_ID_REUSED_WITH_DIFFERENT_BINDING"
    finally:
        second_gate.close()

def test_runtime_environment_is_bound_to_authorization_and_analysis_input(tmp_path, monkeypatch):
    import tessera_ifc.governed_execution as governed

    gate = make_gate(tmp_path / "ifc-ir-runtime-binding.sqlite")
    try:
        monkeypatch.setattr(
            governed, "_runtime_environment",
            lambda: {
                "python_implementation": "CPython",
                "python_version": "3.12.test-a",
                "platform_system": "TestOS",
                "platform_release": "1",
                "platform_machine": "x86_64",
                "libc": ["glibc", "2.0"],
                "distributions": {"openseespy": "3.8.0.0"},
            },
        )
        first = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-ENV", run_id="IFC-RUN-ENV-A",
            execution_authorization_verifier=verify_execution_authorization,
        )
        monkeypatch.setattr(
            governed, "_runtime_environment",
            lambda: {
                "python_implementation": "CPython",
                "python_version": "3.13.test-b",
                "platform_system": "TestOS",
                "platform_release": "1",
                "platform_machine": "x86_64",
                "libc": ["glibc", "2.0"],
                "distributions": {"openseespy": "3.8.0.0"},
            },
        )
        second = execute_ifc_ir_with_cal(
            validated_fixture_ir(), cal_gate=gate,
            revision_id="IFC-REV-ENV", run_id="IFC-RUN-ENV-B",
            execution_authorization_verifier=verify_execution_authorization,
        )
        assert first["cal_verdict"] == second["cal_verdict"] == "PASS"
        assert first["runtime_environment_hash"] != second["runtime_environment_hash"]
        assert first["analysis_input_hash"] != second["analysis_input_hash"]
        assert (
            first["execution_authorization"]["runtime_environment_hash"]
            != second["execution_authorization"]["runtime_environment_hash"]
        )
    finally:
        gate.close()

