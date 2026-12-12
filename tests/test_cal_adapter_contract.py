from types import SimpleNamespace

import pytest

from tessera_adapters.cal_engine import (
    CALStructuralGate,
    _ADAPTER_ID,
    _ADAPTER_VERSION,
    _OPERATION,
    _PROTOCOL,
    _VERIFIER_ID,
)


def make_gate(tmp_path):
    return CALStructuralGate(
        tmp_path / "cal-ledger.sqlite",
        authorization_service=SimpleNamespace(grants={}),
        principal_id="tessera-test-runtime",
    )


def envelope(request, **payload):
    return {
        "protocol": _PROTOCOL,
        "request_id": request["request_id"],
        "ok": True,
        **payload,
    }


def admitted_response(request):
    return envelope(
        request,
        decision="ADMIT",
        admission_id="admission-001",
        binding_hash="a" * 64,
        ledger={"sequence": 1, "event_hash": "b" * 64},
    )


def verified_response(request, *, decision="PASS", closure_valid=True):
    return envelope(
        request,
        decision=decision,
        admission_id="admission-001",
        binding_hash="a" * 64,
        result_hash="c" * 64,
        verdict={
            "verdict": decision,
            "verifier_id": _VERIFIER_ID,
            "reason": "Independent structural reconciliation.",
            "evidence": {
                "checks": {"displacement_m": {"passed": True}},
                "max_errors": {"displacement_m": 0.0},
                "tolerances": {"displacement_m": 1e-10},
            },
        },
        ledger={
            "sequence": 2,
            "event_hash": "d" * 64,
            "closure_valid": closure_valid,
        },
    )


def admit_fixture(gate, monkeypatch):
    captured = {}

    def request_handler(request):
        captured["admit"] = request
        return admitted_response(request)

    monkeypatch.setattr(gate, "_request", request_handler)
    admission = gate.admit(
        project_id="project-01",
        revision_id="revision-07",
        run_id="run-001",
        model_fingerprint="e" * 64,
        model={"nodes": {"1": [0.0, 0.0]}, "members": []},
        load_case={"load_N": 1000.0, "load_node": 3},
        tolerances={"displacement_m": 1e-10},
    )
    return admission, captured


def test_admission_returns_complete_immutable_run_identity(tmp_path, monkeypatch):
    gate = make_gate(tmp_path)
    admission, captured = admit_fixture(gate, monkeypatch)

    execution = captured["admit"]["payload"]["execution"]
    assert admission["status"] == "ADMITTED"
    assert admission["project_id"] == execution["project_id"] == "project-01"
    assert admission["revision_id"] == execution["revision_id"] == "revision-07"
    assert admission["run_id"] == execution["run_id"] == "run-001"
    assert admission["operation"] == execution["operation"] == _OPERATION
    assert admission["input_hash"] == execution["input_hash"]
    assert admission["model_fingerprint"] == execution["model_fingerprint"]
    assert admission["external_system"] == execution["external_system"] == "OpenSeesPy"
    assert admission["adapter_id"] == execution["adapter_id"] == _ADAPTER_ID
    assert admission["adapter_version"] == execution["adapter_version"] == _ADAPTER_VERSION
    assert admission["cal_ledger_valid"] is True


def test_verification_binds_every_admission_identity_field(tmp_path, monkeypatch):
    gate = make_gate(tmp_path)
    admission, captured = admit_fixture(gate, monkeypatch)

    def request_handler(request):
        captured["verify"] = request
        return verified_response(request)

    monkeypatch.setattr(gate, "_request", request_handler)
    result = gate.verify(
        admission=admission,
        solver_result={"displacements": {"3": [0.0, -0.01]}},
        reference_result={"displacements": {"3": [0.0, -0.01]}},
        tolerances={"displacement_m": 1e-10},
    )

    execution = captured["verify"]["payload"]["execution_result"]
    for field in (
        "project_id", "revision_id", "run_id", "operation", "input_hash",
        "model_fingerprint", "external_system", "adapter_id", "adapter_version",
    ):
        assert execution[field] == admission[field]

    assert result["status"] == "VERIFICATION_PASSED"
    assert result["cal_verdict"] == "PASS"
    assert result["cal_closure_valid"] is True
    assert result["cal_ledger_valid"] is True


@pytest.mark.parametrize(
    ("decision", "expected_status"),
    [
        ("FAIL", "VERIFICATION_FAILED"),
        ("ABSTAIN", "VERIFICATION_ABSTAINED"),
    ],
)
def test_cal_fail_and_abstain_dispositions_are_preserved(
    tmp_path, monkeypatch, decision, expected_status
):
    gate = make_gate(tmp_path)
    admission, _ = admit_fixture(gate, monkeypatch)
    monkeypatch.setattr(
        gate, "_request",
        lambda request: verified_response(request, decision=decision),
    )

    result = gate.verify(
        admission=admission,
        solver_result={"result": 1},
        reference_result={"result": 2},
        tolerances={"displacement_m": 1e-10},
    )
    assert result["status"] == expected_status
    assert result["cal_verdict"] == decision


def test_invalid_closure_cannot_become_pass(tmp_path, monkeypatch):
    gate = make_gate(tmp_path)
    admission, _ = admit_fixture(gate, monkeypatch)
    monkeypatch.setattr(
        gate, "_request",
        lambda request: verified_response(request, closure_valid=False),
    )

    result = gate.verify(
        admission=admission,
        solver_result={"result": 1},
        reference_result={"result": 1},
        tolerances={"displacement_m": 1e-10},
    )
    assert result["status"] == "VERIFICATION_ABSTAINED"
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_closure_valid"] is False


def test_missing_admission_identity_abstains_before_transport(tmp_path, monkeypatch):
    gate = make_gate(tmp_path)
    called = False

    def forbidden_transport(_request):
        nonlocal called
        called = True
        raise AssertionError("transport must not be called for an incomplete admission")

    monkeypatch.setattr(gate, "_request", forbidden_transport)
    result = gate.verify(
        admission={"cal_admission_id": "admission-001"},
        solver_result={},
        reference_result={},
        tolerances={},
    )
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_closure_valid"] is False
    assert called is False


def test_admission_rejection_is_not_misreported_as_pass_or_generic_success(tmp_path, monkeypatch):
    gate = make_gate(tmp_path)

    def reject(request):
        return envelope(
            request,
            ok=False,
            decision="REJECT",
            error_code="AUTHORIZATION_DENIED",
            ledger={"sequence": 1, "event_hash": "f" * 64, "integrity_valid": True},
        )

    monkeypatch.setattr(gate, "_request", reject)
    result = gate.admit(
        project_id="project-01",
        revision_id="revision-07",
        run_id="run-denied",
        model_fingerprint="e" * 64,
        model={"nodes": {}, "members": []},
        load_case={"load_N": 1000.0},
        tolerances={"displacement_m": 1e-10},
    )
    assert result["status"] == "VERIFICATION_ABSTAINED"
    assert result["cal_verdict"] == "REJECT"
    assert result["cal_reason"] == "AUTHORIZATION_DENIED"
    assert result["cal_closure_valid"] is False


@pytest.mark.parametrize(
    "mutation",
    ["wrong_admission", "wrong_binding", "wrong_verifier", "wrong_verdict", "bad_ledger_hash"],
)
def test_mismatched_cal_closure_context_abstains(tmp_path, monkeypatch, mutation):
    gate = make_gate(tmp_path)
    admission, _ = admit_fixture(gate, monkeypatch)

    def tampered_response(request):
        response = verified_response(request)
        if mutation == "wrong_admission":
            response["admission_id"] = "another-admission"
        elif mutation == "wrong_binding":
            response["binding_hash"] = "f" * 64
        elif mutation == "wrong_verifier":
            response["verdict"]["verifier_id"] = "unregistered.verifier"
        elif mutation == "wrong_verdict":
            response["verdict"]["verdict"] = "FAIL"
        elif mutation == "bad_ledger_hash":
            response["ledger"]["event_hash"] = "not-a-digest"
        return response

    monkeypatch.setattr(gate, "_request", tampered_response)
    result = gate.verify(
        admission=admission,
        solver_result={"result": 1},
        reference_result={"result": 1},
        tolerances={"displacement_m": 1e-10},
    )
    assert result["status"] == "VERIFICATION_ABSTAINED"
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["cal_closure_valid"] is False
