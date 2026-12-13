from dataclasses import replace
from types import SimpleNamespace

import pytest

from tessera_core.continuous_moment_f1_adapter import (
    ContinuousMomentHandoffError,
    build_continuous_cb_handoff,
)
from tessera_core.w_beam_f2_contract import AnalysisIdentity
from tessera_core.w_beam_f2_verifier import verify_continuous_cb_profile


H_MODEL = "a" * 64
H_RESULT = "b" * 64


def make_result(**overrides):
    provenance = SimpleNamespace(
        model_artifact_sha256="c" * 64,
        model_fingerprint_sha256=H_MODEL,
        geometry_sha256="d" * 64,
        load_sha256="e" * 64,
        end_actions_sha256="f" * 64,
        analysis_result_sha256=H_RESULT,
        solver="OpenSeesPy",
        solver_version="3.8.0.0",
        member_id="B-01",
        load_combination_id="LC-01",
        moment_component="LOCAL_MAJOR_AXIS_MX",
        units="N,m",
        local_axis_id="member-local-y-positive",
        formulation_id="EULER_BERNOULLI_2D_EQUILIBRIUM_RECOVERY_0.1",
    )
    provenance.__dict__.update(overrides)
    interval = SimpleNamespace(
        x_start=0.0,
        x_end=4.0,
        start_shear=4.0,
        start_moment=0.0,
        q0=1.0,
        q1=0.0,
    )

    def moment_at(x):
        return 4.0 * x - 0.5 * x * x

    def f1(start, end):
        length = end - start
        return SimpleNamespace(
            segment_start=start,
            segment_end=end,
            m_max_abs=8.0,
            m_quarter_abs=abs(moment_at(start + 0.25 * length)),
            m_midspan_abs=abs(moment_at(start + 0.50 * length)),
            m_three_quarter_abs=abs(moment_at(start + 0.75 * length)),
        )

    return SimpleNamespace(
        status="ANALYTIC_EQUILIBRIUM_RECOVERY_BOUNDED",
        member_length=4.0,
        provenance=provenance,
        moment_intervals=(interval,),
        f1_1_segment_ordinates=f1,
    )


def identity():
    return AnalysisIdentity(
        solver="OpenSeesPy",
        solver_version="3.8.0.0",
        model_fingerprint_sha256=H_MODEL,
        result_sha256=H_RESULT,
        load_combination_id="LC-01",
    )


def handoff(result=None, **kwargs):
    return build_continuous_cb_handoff(
        make_result() if result is None else result,
        analysis_identity=identity(),
        member_id="B-01",
        segment_id="B-01-U1",
        segment_start_m=0.0,
        segment_end_m=4.0,
        expected_local_axis_id="member-local-y-positive",
        **kwargs,
    )


def test_exact_profile_builds_f1_1_evidence_without_piecewise_linearization():
    result = handoff()
    cb = result.cb_evidence
    assert cb.m_max_abs_nm == pytest.approx(8.0)
    assert cb.m_quarter_abs_nm == pytest.approx(3.5)
    assert cb.m_midspan_abs_nm == pytest.approx(6.0)
    assert cb.m_three_quarter_abs_nm == pytest.approx(7.5)
    assert cb.source_result_sha256 == H_RESULT
    assert result.profile_evidence.source_sha256 == result.profile_sha256
    assert result.profile_evidence.reviewer_disposition == "PENDING"
    assert result.independent_profile_check == "EXACT_PROFILE_RECOMPUTED"


@pytest.mark.parametrize(
    "field,value",
    [
        ("solver", "OtherSolver"),
        ("solver_version", "0.0"),
        ("model_fingerprint_sha256", "0" * 64),
        ("analysis_result_sha256", "1" * 64),
        ("load_combination_id", "LC-02"),
        ("member_id", "B-02"),
        ("moment_component", "LOCAL_MINOR_AXIS_MY"),
        ("units", "kip,ft"),
        ("local_axis_id", "global-y"),
    ],
)
def test_identity_mismatch_abstains(field, value):
    with pytest.raises(ContinuousMomentHandoffError, match="ANALYSIS_MEMBER_LOAD_AXIS_OR_UNITS_MISMATCH"):
        handoff(make_result(**{field: value}))


def test_reported_profile_must_match_independent_recomputation():
    result = make_result()
    result.f1_1_segment_ordinates = lambda a, b: SimpleNamespace(
        m_max_abs=7.0,
        m_quarter_abs=3.5,
        m_midspan_abs=6.0,
        m_three_quarter_abs=7.5,
    )
    with pytest.raises(ContinuousMomentHandoffError, match="INDEPENDENT_PROFILE_RECOMPUTATION_MISMATCH"):
        handoff(result)


def test_segment_outside_member_abstains():
    with pytest.raises(ContinuousMomentHandoffError, match="SEGMENT_BOUNDS_OR_ID_INVALID"):
        build_continuous_cb_handoff(
            make_result(),
            analysis_identity=identity(),
            member_id="B-01",
            segment_id="B-01-U1",
            segment_start_m=0.0,
            segment_end_m=5.0,
            expected_local_axis_id="member-local-y-positive",
        )


def test_kilonewton_metre_profile_is_converted_to_newton_metres():
    result = make_result(units="kN,m")
    handoff_result = build_continuous_cb_handoff(
        result,
        analysis_identity=identity(),
        member_id="B-01",
        segment_id="B-01-U1",
        segment_start_m=0.0,
        segment_end_m=4.0,
        expected_local_axis_id="member-local-y-positive",
        expected_units="kN,m",
    )
    assert handoff_result.cb_evidence.m_max_abs_nm == pytest.approx(8000.0)
    assert handoff_result.cb_evidence.m_quarter_abs_nm == pytest.approx(3500.0)



def test_independent_verifier_rejects_tampered_cb_ordinate():
    result = make_result()
    good = handoff(result)
    tampered_cb = good.cb_evidence.model_copy(update={"m_max_abs_nm": 7.0})
    tampered = replace(good, cb_evidence=tampered_cb)
    report = verify_continuous_cb_profile(
        result,
        tampered,
        analysis_identity=identity(),
        member_id="B-01",
        segment_id="B-01-U1",
        segment_start_m=0.0,
        segment_end_m=4.0,
        expected_local_axis_id="member-local-y-positive",
        expected_units="N,m",
    )
    assert report["independent_profile_agrees"] is False
    assert report["checks"]["m_max"] is False
    assert report["engineering_approval"] == "NOT_PROVIDED"



def test_unsupported_recovery_formulation_abstains():
    with pytest.raises(ContinuousMomentHandoffError, match="RECOVERY_FORMULATION_UNSUPPORTED"):
        handoff(make_result(formulation_id="FORCE_BEAM_COLUMN_UNKNOWN"))


def test_incomplete_member_profile_partition_abstains():
    result = make_result()
    result.moment_intervals = (
        result.moment_intervals[0],
        SimpleNamespace(
            x_start=4.1,
            x_end=5.0,
            start_shear=0.0,
            start_moment=8.0,
            q0=0.0,
            q1=0.0,
        ),
    )
    with pytest.raises(ContinuousMomentHandoffError, match="PROFILE_INTERVAL_PARTITION_GAP_OR_OVERLAP"):
        handoff(result)
