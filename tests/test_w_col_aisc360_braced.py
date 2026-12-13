import copy
import math

import pytest

from tessera_core.w_col_aisc360_braced import (
    TEMPLATE_ID,
    TEMPLATE_VERSION,
    evaluate_w_col,
    finalize_w_col_artifact,
    verify_w_col_result,
)


def valid_input(**overrides):
    data = {
        "template_id": TEMPLATE_ID,
        "template_version": TEMPLATE_VERSION,
        "member_id": "C-01",
        "method": "LRFD",
        "axial_demand_n": 300_000.0,
        "demand_radius_n": 10_000.0,
        "material": {
            "designation": "A992",
            "fy_pa": 345e6,
            "elastic_modulus_pa": 200e9,
        },
        "section": {
            "designation": "W-SAMPLE",
            "gross_area_m2": 0.012,
            "minimum_radius_of_gyration_m": 0.075,
            "local_elements_confirmed_non_slender": True,
        },
        "effective_length": {
            "kl_m": 3.5,
            "justification": "Engineer-provided effective length from reviewed frame model.",
        },
        "bracing": {
            "adequacy_confirmed": True,
            "justification": "Lateral restraint adequacy separately confirmed by engineer.",
        },
    }
    data.update(overrides)
    return data


def test_safe_demand_interval_passes_and_cal_independently_verifies():
    result = evaluate_w_col(valid_input())
    assert result["verdict"] == "PASS"
    assert result["dcr_interval"][1] <= 1.0
    evidence = verify_w_col_result(result)
    assert evidence["cal_verdict"] == "PASS"
    assert evidence["verified_manifest_sha256"] == result["manifest_sha256"]


def test_entire_demand_interval_above_capacity_fails():
    data = valid_input(axial_demand_n=4_000_000.0, demand_radius_n=10_000.0)
    result = evaluate_w_col(data)
    assert result["verdict"] == "FAIL"
    assert result["dcr_interval"][0] > 1.0
    assert verify_w_col_result(result)["cal_verdict"] == "PASS"


def test_capacity_crossing_interval_abstains():
    safe = evaluate_w_col(valid_input())
    pc = safe["available_strength_n"]
    result = evaluate_w_col(valid_input(
        axial_demand_n=pc, demand_radius_n=0.1 * pc,
    ))
    assert result["verdict"] == "ABSTAIN"
    assert verify_w_col_result(result)["cal_verdict"] == "PASS"


@pytest.mark.parametrize(
    "patch,reason",
    [
        ({"template_version": "99.0"}, "UNSUPPORTED_TEMPLATE_OR_VERSION"),
        ({"method": "LRFD-ASD"}, "METHOD_MUST_BE_LRFD_OR_ASD"),
        ({"section": {
            "designation": "W", "gross_area_m2": 0.01,
            "minimum_radius_of_gyration_m": 0.05,
            "local_elements_confirmed_non_slender": False,
        }}, "LOCAL_SLENDERNESS_NOT_CONFIRMED"),
        ({"bracing": {
            "adequacy_confirmed": False, "justification": "Not checked",
        }}, "BRACING_ADEQUACY_NOT_CONFIRMED"),
        ({"effective_length": {"kl_m": 3.0, "justification": ""}},
         "EFFECTIVE_LENGTH_JUSTIFICATION_REQUIRED"),
    ],
)
def test_unsupported_or_unconfirmed_scope_abstains(patch, reason):
    result = evaluate_w_col(valid_input(**patch))
    assert result["verdict"] == "ABSTAIN"
    assert reason in result["reason"]


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True])
def test_nonfinite_or_boolean_demand_abstains(bad):
    result = evaluate_w_col(valid_input(axial_demand_n=bad))
    assert result["verdict"] == "ABSTAIN"


def test_manifest_tampering_is_rejected():
    result = evaluate_w_col(valid_input())
    changed = copy.deepcopy(result)
    changed["available_strength_n"] *= 1.01
    assert verify_w_col_result(changed)["cal_verdict"] == "ABSTAIN"


def test_independent_verifier_rejects_forged_dcr_interval_even_with_rehashed_manifest():
    from hashlib import sha256
    import json

    result = evaluate_w_col(valid_input())
    changed = copy.deepcopy(result)
    changed["dcr_interval"] = [0.0, 0.0]
    body = dict(changed)
    body.pop("manifest_sha256")
    changed["manifest_sha256"] = sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    assert verify_w_col_result(changed)["cal_verdict"] == "ABSTAIN"


def test_cal_verified_artifact_remains_pending_eor_even_when_pilot_template_is_approved():
    result = evaluate_w_col(valid_input())
    cal = verify_w_col_result(result)
    pending = finalize_w_col_artifact(
        result, cal, run_mode="certified_pilot",
        template_approved_for_pilot=False,
    )
    assert pending["artifact_status"] == "DRAFT_UNVERIFIED"
    assert pending["professional_approval"] == "PENDING"
    assert pending["pilot_template_approved"] is False

    approved = finalize_w_col_artifact(
        result, cal, run_mode="certified_pilot",
        template_approved_for_pilot=True,
    )
    assert approved["artifact_status"] == "VERIFIED_PENDING_EOR"
    assert approved["professional_approval"] == "PENDING"
    assert approved["pilot_template_approved"] is True


def test_invalid_pilot_approval_type_fails_closed():
    result = evaluate_w_col(valid_input())
    cal = verify_w_col_result(result)
    for invalid in ("true", 1, None):
        status = finalize_w_col_artifact(
            result, cal, run_mode="certified_pilot",
            template_approved_for_pilot=invalid,
        )
        assert status["artifact_status"] == "DRAFT_UNVERIFIED"
        assert status["reason"] == "INVALID_PILOT_APPROVAL_STATUS"


def test_shadow_never_certifies():
    result = evaluate_w_col(valid_input())
    cal = verify_w_col_result(result)
    status = finalize_w_col_artifact(
        result, cal, run_mode="shadow", template_approved_for_pilot=True,
    )
    assert status["artifact_status"] == "SHADOW_ONLY"


def test_cal_evidence_from_different_manifest_cannot_certify():
    result = evaluate_w_col(valid_input())
    cal = verify_w_col_result(result)
    forged = dict(cal, verified_manifest_sha256="0" * 64)
    status = finalize_w_col_artifact(
        result, forged, run_mode="certified_pilot",
        template_approved_for_pilot=True,
    )
    assert status["artifact_status"] == "DRAFT_UNVERIFIED"



def test_cal_rejects_rehashed_forged_production_diagnostics():
    from hashlib import sha256
    import json

    result = evaluate_w_col(valid_input())
    changed = copy.deepcopy(result)
    changed["production_calculation"]["calculation"]["critical_stress_fcr_pa"] *= 1.01
    body = dict(changed)
    body.pop("manifest_sha256")
    changed["manifest_sha256"] = sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    evidence = verify_w_col_result(changed)
    assert evidence["cal_verdict"] == "ABSTAIN"
    assert "PRODUCTION_CALCULATION_DIAGNOSTICS_MISMATCH" in evidence["reason"]


def test_cal_rejects_rehashed_forged_demand_interval_and_clause():
    from hashlib import sha256
    import json

    result = evaluate_w_col(valid_input())
    changed = copy.deepcopy(result)
    changed["demand_interval_n"] = [0.0, 0.0]
    body = dict(changed)
    body.pop("manifest_sha256")
    changed["manifest_sha256"] = sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    assert verify_w_col_result(changed)["cal_verdict"] == "ABSTAIN"

    changed = copy.deepcopy(result)
    changed["clause_id"] = "AISC360-22:E4"
    body = dict(changed)
    body.pop("manifest_sha256")
    changed["manifest_sha256"] = sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    assert verify_w_col_result(changed)["cal_verdict"] == "ABSTAIN"



@pytest.mark.parametrize(
    "method,expected_capacity_kips",
    [("LRFD", 893.0), ("ASD", 594.0)],
)
def test_aisc_v16_example_e1c_w14x132_golden_vector(method, expected_capacity_kips):
    # AISC v16.0 Companion, Vol. 1, Example E.1C, pp. E-8 to E-9.
    # Published Manual-table available strengths are rounded to whole kips.
    inch_to_m = 0.0254
    foot_to_m = 0.3048
    ksi_to_pa = 6_894_757.293168
    kip_to_n = 4_448.2216152605
    data = valid_input(
        method=method,
        axial_demand_n=100_000.0,
        demand_radius_n=0.0,
        material={
            "designation": "ASTM A992/A992M",
            "fy_pa": 50.0 * ksi_to_pa,
            "elastic_modulus_pa": 29_000.0 * ksi_to_pa,
        },
        section={
            "designation": "W14x132",
            "gross_area_m2": 38.8 * inch_to_m**2,
            "minimum_radius_of_gyration_m": 3.76 * inch_to_m,
            "local_elements_confirmed_non_slender": True,
        },
        effective_length={
            "kl_m": 30.0 * foot_to_m,
            "justification": "AISC v16.0 Example E.1C: pinned-pinned, 30 ft both axes.",
        },
    )
    result = evaluate_w_col(data)
    assert result["verdict"] == "PASS"
    assert result["available_strength_n"] / kip_to_n == pytest.approx(
        expected_capacity_kips, abs=0.5,
    )
    assert verify_w_col_result(result)["cal_verdict"] == "PASS"



def test_w_column_cal_sidecar_admission_verification_and_durable_closure(tmp_path):
    pytest.importorskip("cal")
    from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger
    from tessera_adapters.cal_engine import CALWColumnGate

    principal = "w-column-pilot"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({CALWColumnGate.operation}),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "w-column-cal.sqlite"
    gate = CALWColumnGate(
        ledger_path,
        authorization_service=authorization,
        principal_id=principal,
    )
    data = valid_input()
    try:
        admission = gate.admit(
            project_id="PROJECT-WCOL-01",
            revision_id="REVISION-03",
            run_id="RUN-WCOL-001",
            w_col_input=data,
        )
        assert admission["status"] == "ADMITTED", admission
        result = evaluate_w_col(data)
        verified = gate.verify(admission=admission, result=result)
        assert verified["cal_verdict"] == "PASS", verified
        assert verified["cal_ledger_valid"] is True
        assert verified["cal_closure_valid"] is True
        # Only an explicit pilot-template approval may promote the software artifact.
        certified = finalize_w_col_artifact(
            result, verified, run_mode="certified_pilot",
            template_approved_for_pilot=True,
        )
        assert certified["artifact_status"] == "VERIFIED_PENDING_EOR"
        assert certified["professional_approval"] == "PENDING"
        not_approved = finalize_w_col_artifact(
            result, verified, run_mode="certified_pilot",
            template_approved_for_pilot=False,
        )
        assert not_approved["artifact_status"] == "DRAFT_UNVERIFIED"

        with EvidenceLedger(ledger_path) as ledger:
            events = ledger.replay()
            assert ledger.verify().valid
        admitted = [e for e in events if e.event_type == "cal.external.admitted"]
        closed = [e for e in events if e.event_type == "cal.external.verified"]
        assert len(admitted) == 1
        assert len(closed) == 1
        assert closed[0].payload["verdict"] == "PASS"
        assert closed[0].payload["verifier_id"] == CALWColumnGate.verifier_id
    finally:
        gate.close()


def test_w_column_cal_sidecar_rejects_changed_revision_identity(tmp_path):
    pytest.importorskip("cal")
    from cal import AuthorizationGrant, AuthorizationService
    from tessera_adapters.cal_engine import CALWColumnGate

    principal = "w-column-identity-test"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({CALWColumnGate.operation}),
            scopes=frozenset({"execute"}),
        )
    })
    gate = CALWColumnGate(
        tmp_path / "w-column-identity.sqlite",
        authorization_service=authorization,
        principal_id=principal,
    )
    data = valid_input()
    try:
        admission = gate.admit(
            project_id="PROJECT-WCOL-02",
            revision_id="REVISION-03",
            run_id="RUN-WCOL-002",
            w_col_input=data,
        )
        assert admission["status"] == "ADMITTED", admission
        tampered_admission = dict(admission)
        tampered_admission["revision_id"] = "REVISION-04"
        rejected = gate.verify(
            admission=tampered_admission,
            result=evaluate_w_col(data),
        )
        assert rejected["cal_verdict"] == "ABSTAIN"
        assert rejected["cal_closure_valid"] is False
    finally:
        gate.close()


@pytest.mark.parametrize(
    ("case", "expected_verdict"),
    [("over_capacity", "FAIL"), ("crossing_interval", "ABSTAIN")],
)
def test_w_column_cal_sidecar_preserves_fail_and_abstain(tmp_path, case, expected_verdict):
    pytest.importorskip("cal")
    from cal import AuthorizationGrant, AuthorizationService
    from tessera_adapters.cal_engine import CALWColumnGate

    principal = f"w-column-{case}"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({CALWColumnGate.operation}),
            scopes=frozenset({"execute"}),
        )
    })
    gate = CALWColumnGate(
        tmp_path / f"{case}.sqlite",
        authorization_service=authorization,
        principal_id=principal,
    )
    data = valid_input()
    if case == "over_capacity":
        data["axial_demand_n"] = 4_000_000.0
        data["demand_radius_n"] = 10_000.0
    else:
        reference = evaluate_w_col(data)
        capacity = reference["available_strength_n"]
        data["axial_demand_n"] = capacity
        data["demand_radius_n"] = 0.1 * capacity
    try:
        admission = gate.admit(
            project_id=f"PROJECT-{case}",
            revision_id="REVISION-01",
            run_id=f"RUN-{case}",
            w_col_input=data,
        )
        assert admission["status"] == "ADMITTED", admission
        result = evaluate_w_col(data)
        assert result["verdict"] == expected_verdict
        verified = gate.verify(admission=admission, result=result)
        assert verified["cal_verdict"] == expected_verdict, verified
        assert verified["cal_closure_valid"] is True
        finalized = finalize_w_col_artifact(
            result, verified, run_mode="certified_pilot",
            template_approved_for_pilot=True,
        )
        assert finalized["artifact_status"] == "DRAFT_UNVERIFIED"
    finally:
        gate.close()
