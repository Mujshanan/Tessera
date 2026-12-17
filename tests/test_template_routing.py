import math

import pytest

from tessera_core.template_routing import (
    EngineeringResult,
    ScopeDecision,
    TemplateDefinition,
    TemplateRegistry,
    TemplateVerdict,
    VariantDefinition,
    combine_verdicts,
)


def accept(_payload):
    return ScopeDecision.accept()


def make_registry(calls=None):
    calls = calls if calls is not None else {"shear": 0, "base": 0}

    def shear(payload):
        calls["shear"] += 1
        demand = payload.params["shear_kn"]
        capacity = payload.params["shear_capacity_kn"]
        dcr = demand / capacity
        verdict = TemplateVerdict.PASS if dcr <= 1.0 else TemplateVerdict.FAIL
        return EngineeringResult(verdict, dcr, "TEST-SHEAR")

    def base(_payload):
        calls["base"] += 1
        return EngineeringResult(TemplateVerdict.PASS, 0.5, "TEST-BASE")

    registry = TemplateRegistry()
    registry.register(TemplateDefinition(
        "steel_connection_test", "1.0.0", "a" * 64, "b" * 64, accept,
        {
            "shear_tab": VariantDefinition("shear_tab", frozenset({"shear_kn", "shear_capacity_kn"}), accept, shear),
            "base_plate": VariantDefinition("base_plate", frozenset({"axial_kn"}), accept, base),
        },
    ))
    return registry, calls


def payload(variant="shear_tab", params=None, **extra):
    result = {
        "member_id": "J14",
        "template_id": "steel_connection_test",
        "template_version": "1.0.0",
        "variant": variant,
        "params": params if params is not None else {"shear_kn": 100.0, "shear_capacity_kn": 200.0},
        "box_radii": {"shear_kn": 5.0},
    }
    result.update(extra)
    return result


def test_supported_variant_dispatches_to_its_handler():
    registry, calls = make_registry()
    result = registry.dispatch(payload())
    assert result.verdict is TemplateVerdict.PASS
    assert result.engineering_result.dcr == pytest.approx(0.5)
    assert len(result.input_sha256) == 64
    assert result.contract_sha256 == "a" * 64
    assert result.implementation_sha256 == "b" * 64
    assert calls == {"shear": 1, "base": 0}


def test_unsupported_variant_abstains_before_any_evaluator_runs():
    registry, calls = make_registry()
    result = registry.dispatch(payload("moment_gusset_hybrid"))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.engineering_result is None
    assert calls == {"shear": 0, "base": 0}


def test_payload_cannot_self_assert_scope():
    registry, calls = make_registry()
    result = registry.dispatch(payload(in_scope=True))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert calls == {"shear": 0, "base": 0}


def test_missing_required_variant_parameter_abstains_before_evaluation():
    registry, calls = make_registry()
    result = registry.dispatch(payload(params={"shear_kn": 100.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert "MISSING_REQUIRED_PARAMETERS" in result.reasons[0]
    assert calls == {"shear": 0, "base": 0}


@pytest.mark.parametrize("radius", [-1.0, math.nan, math.inf, True])
def test_invalid_box_radius_abstains(radius):
    registry, calls = make_registry()
    result = registry.dispatch(payload(box_radii={"shear_kn": radius}))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert calls == {"shear": 0, "base": 0}


def test_out_of_scope_geometry_abstains_before_evaluation():
    calls = {"count": 0}

    def bounded_scope(run):
        if run.params.get("bolt_rows", 0) > 4:
            return ScopeDecision.abstain("BOLT_ROW_LIMIT_EXCEEDED")
        return ScopeDecision.accept()

    def evaluate(_run):
        calls["count"] += 1
        return EngineeringResult(TemplateVerdict.PASS, 0.2, "TEST")

    registry = TemplateRegistry()
    registry.register(TemplateDefinition(
        "conn", "1", "a" * 64, "b" * 64, accept,
        {"shear_tab": VariantDefinition("shear_tab", frozenset({"bolt_rows"}), bounded_scope, evaluate)},
    ))
    result = registry.dispatch({
        "member_id": "J1", "template_id": "conn", "template_version": "1",
        "variant": "shear_tab", "params": {"bolt_rows": 5},
    })
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.reasons == ("BOLT_ROW_LIMIT_EXCEEDED",)
    assert calls["count"] == 0


def test_nonfinite_numeric_parameter_abstains():
    registry, calls = make_registry()
    result = registry.dispatch(payload(params={"shear_kn": math.nan, "shear_capacity_kn": 200.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert calls == {"shear": 0, "base": 0}


def test_evaluator_exception_is_abstain_not_fail():
    registry = TemplateRegistry()

    def broken(_run):
        raise RuntimeError("solver adapter unavailable")

    registry.register(TemplateDefinition(
        "conn", "1", "a" * 64, "b" * 64, accept,
        {"shear_tab": VariantDefinition("shear_tab", frozenset(), accept, broken)},
    ))
    result = registry.dispatch({
        "member_id": "J1", "template_id": "conn", "template_version": "1",
        "variant": "shear_tab", "params": {},
    })
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.reasons == ("ENGINEERING_EVALUATION_ERROR:RuntimeError",)


def test_verdict_precedence_is_abstain_then_fail_then_pass():
    assert combine_verdicts([TemplateVerdict.PASS, TemplateVerdict.FAIL]) is TemplateVerdict.FAIL
    assert combine_verdicts([TemplateVerdict.FAIL, TemplateVerdict.ABSTAIN]) is TemplateVerdict.ABSTAIN
    assert combine_verdicts([TemplateVerdict.PASS, TemplateVerdict.PASS]) is TemplateVerdict.PASS
    assert combine_verdicts([]) is TemplateVerdict.ABSTAIN


def test_unknown_template_version_abstains():
    registry, calls = make_registry()
    result = registry.dispatch(payload(template_version="9.9.9"))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.reasons == ("UNKNOWN_TEMPLATE_OR_VERSION",)
    assert calls == {"shear": 0, "base": 0}


def test_box_radius_must_reference_numeric_parameter():
    registry, calls = make_registry()
    result = registry.dispatch(payload(box_radii={"not_a_parameter": 1.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.reasons[0].startswith("UNKNOWN_BOX_AXES:")
    assert calls == {"shear": 0, "base": 0}


def test_template_hashes_are_mandatory_sha256_values():
    with pytest.raises(ValueError, match="contract_sha256"):
        TemplateDefinition("conn", "1", "not-a-hash", "b" * 64, accept, {
            "shear_tab": VariantDefinition("shear_tab", frozenset(), accept,
                lambda _run: EngineeringResult(TemplateVerdict.PASS, 0.1, "TEST")),
        })


def test_duplicate_template_version_cannot_be_registered():
    registry, _calls = make_registry()
    template = TemplateDefinition(
        "steel_connection_test", "1.0.0", "c" * 64, "d" * 64, accept,
        {"shear_tab": VariantDefinition("shear_tab", frozenset(), accept,
            lambda _run: EngineeringResult(TemplateVerdict.PASS, 0.1, "TEST"))},
    )
    with pytest.raises(ValueError, match="duplicate template registration"):
        registry.register(template)
