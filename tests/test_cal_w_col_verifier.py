from cal import TaskSpec, Verdict

from tessera_adapters.cal_w_col_verifier import WColumnVerifier
from tessera_core.w_col_aisc360_braced import evaluate_w_col


def _input(demand=100_000.0):
    return {
        "template_id": "w_col_aisc360_braced",
        "template_version": "ghrs-scale.template.v0.1",
        "member_id": "C1",
        "method": "LRFD",
        "axial_demand_n": demand,
        "demand_radius_n": 0.0,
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
            "justification": "Declared test effective length.",
        },
        "bracing": {
            "adequacy_confirmed": True,
            "justification": "Declared test bracing confirmation.",
        },
    }


def test_registered_w_column_verifier_maps_verified_engineering_pass():
    raw = _input()
    task = TaskSpec(
        "project:revision:run:w-column",
        "steel.w_col.aisc360.e3.evaluate",
        {"w_col_input": raw},
    )
    result = evaluate_w_col(raw)
    verified = WColumnVerifier().verify(task, {"result": result})
    assert verified.verdict is Verdict.PASS
    assert verified.verifier_id == WColumnVerifier.verifier_id


def test_registered_w_column_verifier_maps_verified_engineering_fail():
    raw = _input(demand=1.0e9)
    task = TaskSpec(
        "project:revision:run:w-column",
        "steel.w_col.aisc360.e3.evaluate",
        {"w_col_input": raw},
    )
    result = evaluate_w_col(raw)
    assert result["verdict"] == "FAIL"
    verified = WColumnVerifier().verify(task, {"result": result})
    assert verified.verdict is Verdict.FAIL


def test_registered_w_column_verifier_abstains_on_result_input_substitution():
    raw = _input()
    task = TaskSpec(
        "project:revision:run:w-column",
        "steel.w_col.aisc360.e3.evaluate",
        {"w_col_input": raw},
    )
    substituted = _input(demand=200_000.0)
    result = evaluate_w_col(substituted)
    verified = WColumnVerifier().verify(task, {"result": result})
    assert verified.verdict is Verdict.ABSTAIN


def test_registered_verifier_rejects_rehashed_boolean_strength_diagnostic():
    import copy
    import hashlib
    import json

    raw = _input()
    task = TaskSpec(
        "project:revision:run:w-column",
        "steel.w_col.aisc360.e3.evaluate",
        {"w_col_input": raw},
    )
    result = copy.deepcopy(evaluate_w_col(raw))
    result["available_strength_n"] = True
    body = dict(result)
    body.pop("manifest_sha256")
    result["manifest_sha256"] = hashlib.sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    verified = WColumnVerifier().verify(task, {"result": result})
    assert verified.verdict is Verdict.ABSTAIN


def test_registered_verifier_does_not_call_production_module_verifier(monkeypatch):
    from tessera_core import w_col_aisc360_braced as production

    def forbidden(_):
        raise AssertionError("CAL verifier must not call production-module verifier")

    monkeypatch.setattr(production, "verify_w_col_result", forbidden)
    raw = _input()
    task = TaskSpec(
        "project:revision:run:w-column",
        "steel.w_col.aisc360.e3.evaluate",
        {"w_col_input": raw},
    )
    result = evaluate_w_col(raw)
    verified = WColumnVerifier().verify(task, {"result": result})
    assert verified.verdict is Verdict.PASS
