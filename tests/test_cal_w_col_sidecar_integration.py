import copy

from cal import AuthorizationGrant, AuthorizationService

from tessera_adapters.cal_engine import CALWColumnGate
from tessera_core.w_col_aisc360_braced import evaluate_w_col


def _input(*, demand=100_000.0, radius=1_000.0):
    return {
        "template_id": "w_col_aisc360_braced",
        "template_version": "ghrs-scale.template.v0.1",
        "member_id": "C1",
        "method": "LRFD",
        "axial_demand_n": demand,
        "demand_radius_n": radius,
        "material": {
            "designation": "ASTM A992",
            "fy_pa": 345_000_000.0,
            "elastic_modulus_pa": 200_000_000_000.0,
        },
        "section": {
            "designation": "W14x132",
            "gross_area_m2": 0.025,
            "minimum_radius_of_gyration_m": 0.095,
            "local_elements_confirmed_non_slender": True,
        },
        "effective_length": {
            "kl_m": 3.0,
            "justification": "Engineer-supplied pilot effective length.",
        },
        "bracing": {
            "adequacy_confirmed": True,
            "justification": "Engineer-confirmed pilot bracing.",
        },
    }


def _gate(path):
    principal = "tessera-w-column-integration"
    grant = AuthorizationGrant(
        principal_id=principal,
        operations=frozenset({"steel.w_col.aisc360.e3.evaluate"}),
        scopes=frozenset({"execute"}),
    )
    return CALWColumnGate(
        path,
        authorization_service=AuthorizationService({principal: grant}),
        principal_id=principal,
    )


def _admit(gate, run_id, raw):
    return gate.admit(
        project_id="W-COL-PILOT",
        revision_id="REV-001",
        run_id=run_id,
        w_col_input=raw,
    )


def test_w_column_real_sidecar_pass_creates_verified_manifest_bound_closure(tmp_path):
    gate = _gate(tmp_path / "cal-wcol.sqlite")
    raw = _input()
    admission = _admit(gate, "PASS-001", raw)
    assert admission["status"] == "ADMITTED", admission

    result = evaluate_w_col(raw)
    checked = gate.verify(admission=admission, result=result)
    assert checked["cal_verdict"] == "PASS", checked
    assert checked["cal_closure_valid"] is True
    assert checked["cal_ledger_valid"] is True
    assert checked["verified_manifest_sha256"] == result["manifest_sha256"]
    assert checked["verified_input_sha256"] == result["input_sha256"]


def test_w_column_real_sidecar_retains_verified_engineering_fail(tmp_path):
    gate = _gate(tmp_path / "cal-wcol-fail.sqlite")
    raw = _input(demand=1.0e9, radius=0.0)
    admission = _admit(gate, "FAIL-001", raw)
    assert admission["status"] == "ADMITTED", admission

    result = evaluate_w_col(raw)
    assert result["verdict"] == "FAIL"
    checked = gate.verify(admission=admission, result=result)
    assert checked["cal_verdict"] == "FAIL", checked
    assert checked["cal_closure_valid"] is True


def test_w_column_real_sidecar_abstains_on_crossing_interval(tmp_path):
    gate = _gate(tmp_path / "cal-wcol-crossing.sqlite")
    raw = _input(demand=1.0e8, radius=1.0e8)
    admission = _admit(gate, "ABSTAIN-001", raw)
    assert admission["status"] == "ADMITTED", admission

    result = evaluate_w_col(raw)
    assert result["verdict"] == "ABSTAIN"
    checked = gate.verify(admission=admission, result=result)
    assert checked["cal_verdict"] == "ABSTAIN", checked
    assert checked["cal_closure_valid"] is True


def test_w_column_real_sidecar_rejects_tampered_manifest(tmp_path):
    gate = _gate(tmp_path / "cal-wcol-tamper.sqlite")
    raw = _input()
    admission = _admit(gate, "TAMPER-001", raw)
    assert admission["status"] == "ADMITTED", admission

    result = copy.deepcopy(evaluate_w_col(raw))
    result["available_strength_n"] *= 1.01
    checked = gate.verify(admission=admission, result=result)
    assert checked["cal_verdict"] == "ABSTAIN", checked
    assert checked["cal_closure_valid"] is True


def test_w_column_real_sidecar_rejects_result_for_different_input(tmp_path):
    gate = _gate(tmp_path / "cal-wcol-input.sqlite")
    raw = _input()
    admission = _admit(gate, "INPUT-001", raw)
    assert admission["status"] == "ADMITTED", admission

    substituted = evaluate_w_col(_input(demand=150_000.0))
    checked = gate.verify(admission=admission, result=substituted)
    assert checked["cal_verdict"] == "ABSTAIN", checked
    assert checked["cal_closure_valid"] is True


def test_w_column_real_sidecar_rejects_replayed_admission(tmp_path):
    gate = _gate(tmp_path / "cal-wcol-replay.sqlite")
    raw = _input()
    admission = _admit(gate, "REPLAY-001", raw)
    assert admission["status"] == "ADMITTED", admission

    result = evaluate_w_col(raw)
    first = gate.verify(admission=admission, result=result)
    second = gate.verify(admission=admission, result=result)
    assert first["cal_verdict"] == "PASS"
    assert second["cal_verdict"] == "ABSTAIN"
