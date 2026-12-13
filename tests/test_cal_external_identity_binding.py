from types import SimpleNamespace

from tessera_adapters.cal_engine import (
    CALStructuralGate,
    _ADAPTER_ID,
    _ADAPTER_VERSION,
    _OPERATION,
)


def test_cal_client_repeats_complete_admitted_identity_for_verification(tmp_path):
    principal = "tessera-identity-test"
    grant = SimpleNamespace(
        principal_id=principal,
        operations=frozenset({_OPERATION}),
        scopes=frozenset({"execute"}),
    )
    authorization = SimpleNamespace(grants={principal: grant})
    gate = CALStructuralGate(
        tmp_path / "cal-evidence.sqlite",
        authorization_service=authorization,
        principal_id=principal,
    )
    requests = []

    def fake_request(request):
        requests.append(request)
        if request["operation"] == "admit_execution":
            return {
                "decision": "ADMIT",
                "admission_id": "admission-001",
                "binding_hash": "b" * 64,
                "ledger": {"event_hash": "c" * 64},
            }
        return {
            "decision": "PASS",
            "verdict": {
                "verifier_id": "tessera.truss-independent-reconciliation",
                "reason": "identity binding test",
                "evidence": {"checks": {}, "max_errors": {}, "tolerances": {}},
            },
            "ledger": {"event_hash": "d" * 64, "closure_valid": True},
        }

    gate._request = fake_request
    tolerances = {
        "displacement_m": 1e-10,
        "reaction_N": 1e-5,
        "axial_force_N": 1e-5,
    }
    admission = gate.admit(
        project_id="PROJECT-1",
        revision_id="REVISION-7",
        run_id="RUN-42",
        model_fingerprint="a" * 64,
        model={"nodes": {"1": [0.0, 0.0]}, "members": []},
        load_case={"load_N": 100.0},
        tolerances=tolerances,
    )
    result = gate.verify(
        admission=admission,
        solver_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
        reference_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
        tolerances=tolerances,
    )

    assert result["cal_verdict"] == "PASS"
    assert len(requests) == 2
    execution = requests[1]["payload"]["execution_result"]
    assert {
        "project_id": execution["project_id"],
        "revision_id": execution["revision_id"],
        "run_id": execution["run_id"],
        "external_system": execution["external_system"],
        "adapter_id": execution["adapter_id"],
        "adapter_version": execution["adapter_version"],
        "operation": execution["operation"],
        "input_hash": execution["input_hash"],
        "model_fingerprint": execution["model_fingerprint"],
    } == {
        "project_id": "PROJECT-1",
        "revision_id": "REVISION-7",
        "run_id": "RUN-42",
        "external_system": "OpenSeesPy",
        "adapter_id": _ADAPTER_ID,
        "adapter_version": _ADAPTER_VERSION,
        "operation": _OPERATION,
        "input_hash": admission["input_hash"],
        "model_fingerprint": "a" * 64,
    }
