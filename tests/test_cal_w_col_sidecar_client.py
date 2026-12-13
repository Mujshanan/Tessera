from types import SimpleNamespace

import pytest

from tessera_adapters.cal_engine import CALWColumnGate
from tessera_core.w_col_aisc360_braced import evaluate_w_col


def _valid_w_col_input():
    return {
        "template_id": "w_col_aisc360_braced",
        "template_version": "ghrs-scale.template.v0.1",
        "member_id": "C1",
        "method": "LRFD",
        "axial_demand_n": 100_000.0,
        "demand_radius_n": 1_000.0,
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
            "justification": "Engineer-supplied effective length for bounded pilot case.",
        },
        "bracing": {
            "adequacy_confirmed": True,
            "justification": "Engineer-confirmed bracing for bounded pilot case.",
        },
    }


def _gate(tmp_path):
    principal = "tessera-w-column-pilot"
    grant = SimpleNamespace(
        principal_id=principal,
        operations=frozenset({"steel.w_col.aisc360.e3.evaluate"}),
        scopes=frozenset({"execute"}),
    )
    return CALWColumnGate(
        tmp_path / "w-column-cal.sqlite",
        authorization_service=SimpleNamespace(grants={principal: grant}),
        principal_id=principal,
    )


def test_w_column_cal_gate_binds_template_input_and_registered_verifier(tmp_path):
    gate = _gate(tmp_path)
    requests = []

    def fake_request(request):
        requests.append(request)
        if request["operation"] == "admit_execution":
            return {
                "decision": "ADMIT",
                "admission_id": "wcol-admission-1",
                "binding_hash": "b" * 64,
                "ledger": {"event_hash": "c" * 64},
            }
        return {
            "decision": "PASS",
            "verdict": {
                "verifier_id": "tessera.w-col-aisc360-e3-independent",
                "reason": "INDEPENDENT_E3_VERIFICATION:PASS",
                "evidence": {"verification": {
                    "verified_manifest_sha256": "m" * 64,
                    "verified_input_sha256": "i" * 64,
                }},
            },
            "ledger": {"event_hash": "d" * 64, "closure_valid": True},
        }

    gate._request = fake_request
    raw = _valid_w_col_input()
    admission = gate.admit(
        project_id="PILOT-1",
        revision_id="REV-3",
        run_id="RUN-WC-01",
        w_col_input=raw,
    )
    assert admission["status"] == "ADMITTED"
    admit_payload = requests[0]["payload"]
    assert admit_payload["execution"]["operation"] == "steel.w_col.aisc360.e3.evaluate"
    assert admit_payload["cal_binding"]["task"]["inputs"] == {
        "w_col_input": raw,
    }
    assert admit_payload["verifier"]["verifier_id"] == (
        "tessera.w-col-aisc360-e3-independent"
    )
    assert {item["role"] for item in admit_payload["cal_binding"]["artifact_attestation"]["artifacts"]} == {
        "solver", "engineering_dependency", "verifier", "policy", "configuration",
    }

    result = evaluate_w_col(raw)
    checked = gate.verify(admission=admission, result=result)
    assert checked["cal_verdict"] == "PASS"
    assert checked["cal_closure_valid"] is True
    assert checked["verified_manifest_sha256"] == "m" * 64
    assert checked["verified_input_sha256"] == "i" * 64
    execution = requests[1]["payload"]["execution_result"]
    assert execution["project_id"] == "PILOT-1"
    assert execution["revision_id"] == "REV-3"
    assert execution["run_id"] == "RUN-WC-01"
    assert execution["operation"] == "steel.w_col.aisc360.e3.evaluate"
    assert execution["output"]["result"] == result


def test_w_column_cal_gate_abstains_on_non_json_result_before_sidecar(tmp_path):
    gate = _gate(tmp_path)
    admission = {
        "status": "ADMITTED",
        "cal_admission_id": "admission",
        "cal_binding_hash": "b" * 64,
        "project_id": "P",
        "revision_id": "R",
        "run_id": "RUN",
        "external_system": "Tessera",
        "adapter_id": "tessera.w_col_aisc360_braced",
        "adapter_version": "0.1.0",
        "operation": "steel.w_col.aisc360.e3.evaluate",
        "input_hash": "a" * 64,
        "model_fingerprint": "c" * 64,
    }
    calls = []
    gate._request = lambda request: calls.append(request) or {}
    checked = gate.verify(admission=admission, result={"bad": float("nan")})
    assert checked["cal_verdict"] == "ABSTAIN"
    assert calls == []


def test_w_column_cal_gate_abstains_on_incomplete_admission(tmp_path):
    gate = _gate(tmp_path)
    calls = []
    gate._request = lambda request: calls.append(request) or {}
    checked = gate.verify(
        admission={"status": "ADMITTED", "cal_admission_id": "missing-identity"},
        result={"result": "not-reached"},
    )
    assert checked["cal_verdict"] == "ABSTAIN"
    assert "CAL_ADMISSION_IDENTITY_INCOMPLETE" in checked["cal_reason"]
    assert calls == []


@pytest.mark.parametrize("invalid", ["false", 1, None])
def test_w_column_cal_gate_rejects_non_boolean_execution_status_before_sidecar(tmp_path, invalid):
    gate = _gate(tmp_path)
    admission = {
        "status": "ADMITTED",
        "cal_admission_id": "admission",
        "cal_binding_hash": "b" * 64,
        "project_id": "P",
        "revision_id": "R",
        "run_id": "RUN",
        "external_system": "Tessera",
        "adapter_id": "tessera.w_col_aisc360_braced",
        "adapter_version": "0.1.0",
        "operation": "steel.w_col.aisc360.e3.evaluate",
        "input_hash": "a" * 64,
        "model_fingerprint": "c" * 64,
    }
    calls = []
    gate._request = lambda request: calls.append(request) or {}
    checked = gate.verify(
        admission=admission,
        result={"result": "not-reached"},
        execution_succeeded=invalid,
    )
    assert checked["cal_verdict"] == "ABSTAIN"
    assert "EXECUTION_STATUS_MUST_BE_BOOLEAN" in checked["cal_reason"]
    assert calls == []
