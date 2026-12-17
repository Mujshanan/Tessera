import math
import pytest

from prototypes.continuous_moment_envelope import (
    LoadInterval,
    MomentEnvelopeAbstain,
    RecoveryProvenance,
    canonical_artifact_sha256,
    recover_continuous_moment_envelope,
)


P = RecoveryProvenance(
    model_artifact_sha256="e" * 64,
    model_fingerprint_sha256="a" * 64,
    geometry_sha256="b" * 64,
    load_sha256="c" * 64,
    end_actions_sha256="d" * 64,
    analysis_result_sha256="f" * 64,
    solver="OpenSeesPy",
    solver_version="3.8.0.0",
    member_id="B1",
    load_combination_id="LC-01",
    moment_component="LOCAL_MAJOR_AXIS_MX",
    units="N,m",
    
    local_axis_id="member-local-y-positive",
)


def recover(intervals, *, L=4.0, v0=0.0, m0=0.0, vend=0.0, mend=0.0):
    return recover_continuous_moment_envelope(
        member_length=L,
        intervals=intervals,
        start_shear=v0,
        start_moment=m0,
        expected_end_shear=vend,
        expected_end_moment=mend,
        provenance=P,
    )


def test_uniform_load_cantilever_exact_envelope():
    # q=1 kN/m, free end at x=4, fixed-end shear=4 and moment=8.
    result = recover(
        [LoadInterval(0.0, 4.0, (1.0,))],
        v0=4.0, m0=0.0, vend=0.0, mend=8.0,
    )
    assert result.status == "ANALYTIC_EQUILIBRIUM_RECOVERY_BOUNDED"
    assert result.maximum_absolute_moment == pytest.approx(8.0)
    assert result.x_at_maximum == pytest.approx(4.0)
    assert result.terminal_shear == pytest.approx(0.0)
    assert result.terminal_moment == pytest.approx(8.0)


def test_linear_load_finds_interior_shear_zero():
    # q(s)=1+s on [0,2], V(0)=3; V(s)=3-s-s²/2 has positive root ~1.64575.
    root = (-1.0 + math.sqrt(7.0)) / 1.0
    end_v = 3.0 - 2.0 - 2.0
    end_m = 3.0 * 2.0 - 0.5 * 2.0**2 - 2.0**3 / 6.0
    result = recover(
        [LoadInterval(0.0, 2.0, (1.0, 1.0))],
        L=2.0, v0=3.0, m0=0.0, vend=end_v, mend=end_m,
    )
    assert any(x == pytest.approx(root) for x, _ in result.candidate_points)
    assert result.x_at_maximum == pytest.approx(root)


def test_piecewise_partial_span_load_and_unloaded_segment():
    # q=0 on [0,1], q=2 on [1,3]; start actions selected for equilibrium.
    # V(3)=0; M(3)=4. Start V=4, M=0.
    result = recover(
        [LoadInterval(0.0, 1.0, (0.0,)), LoadInterval(1.0, 3.0, (2.0,))],
        L=3.0, v0=4.0, m0=0.0, vend=0.0, mend=8.0,
    )
    assert result.maximum_absolute_moment == pytest.approx(8.0)
    assert result.x_at_maximum == pytest.approx(3.0)


def test_signed_moment_reversal_checks_absolute_envelope():
    result = recover(
        [LoadInterval(0.0, 4.0, (0.0,))],
        v0=-2.0, m0=3.0, vend=-2.0, mend=-5.0,
    )
    assert result.maximum_absolute_moment == pytest.approx(5.0)
    assert result.signed_moment_at_maximum == pytest.approx(-5.0)


def test_discontinuous_load_between_intervals_is_supported_by_partition():
    # q jumps at x=2; shear/moment remain continuous.
    result = recover(
        [LoadInterval(0.0, 2.0, (1.0,)), LoadInterval(2.0, 4.0, (0.0,))],
        v0=2.0, m0=0.0, vend=0.0, mend=2.0,
    )
    assert result.terminal_shear == pytest.approx(0.0)
    assert result.terminal_moment == pytest.approx(2.0)


def test_quadratic_load_abstains():
    with pytest.raises(MomentEnvelopeAbstain, match="LOAD_POLYNOMIAL_DEGREE_UNSUPPORTED"):
        recover([LoadInterval(0.0, 4.0, (1.0, 2.0, 3.0))])


def test_noncontiguous_load_partition_abstains():
    with pytest.raises(MomentEnvelopeAbstain, match="NOT_CONTIGUOUS"):
        recover([LoadInterval(0.0, 1.0, (1.0,)), LoadInterval(1.5, 4.0, (0.0,))])


def test_terminal_equilibrium_mismatch_abstains():
    with pytest.raises(MomentEnvelopeAbstain, match="TERMINAL_MOMENT"):
        recover([LoadInterval(0.0, 4.0, (1.0,))], v0=4.0, m0=0.0, vend=0.0, mend=7.0)


def test_missing_provenance_digest_abstains():
    bad = RecoveryProvenance(
        model_artifact_sha256="e" * 64,
        model_fingerprint_sha256="x",
        geometry_sha256="b" * 64,
        load_sha256="c" * 64,
        end_actions_sha256="d" * 64,
        analysis_result_sha256="f" * 64,
        solver="OpenSeesPy",
        solver_version="3.8.0.0",
        member_id="B1",
        load_combination_id="LC-01",
        moment_component="LOCAL_MAJOR_AXIS_MX",
        units="N,m",
        local_axis_id="local-y",
    )
    with pytest.raises(MomentEnvelopeAbstain, match="PROVENANCE"):
        recover_continuous_moment_envelope(
            member_length=4.0, intervals=[LoadInterval(0.0, 4.0, (1.0,))],
            start_shear=4.0, start_moment=0.0, expected_end_shear=0.0,
            expected_end_moment=8.0, provenance=bad,
        )


def test_unsupported_formulation_abstains():
    bad = RecoveryProvenance(
        model_artifact_sha256="e" * 64,
        model_fingerprint_sha256="a" * 64,
        geometry_sha256="b" * 64,
        load_sha256="c" * 64,
        end_actions_sha256="d" * 64,
        analysis_result_sha256="f" * 64,
        solver="OpenSeesPy",
        solver_version="3.8.0.0",
        member_id="B1",
        load_combination_id="LC-01",
        moment_component="LOCAL_MAJOR_AXIS_MX",
        units="N,m",
        local_axis_id="local-y",
        formulation_id="FORCE_BEAM_COLUMN_INTERPOLATION_UNKNOWN",
    )
    with pytest.raises(MomentEnvelopeAbstain, match="UNSUPPORTED_FORMULATION"):
        recover_continuous_moment_envelope(
            member_length=4.0, intervals=[LoadInterval(0.0, 4.0, (1.0,))],
            start_shear=4.0, start_moment=0.0, expected_end_shear=0.0,
            expected_end_moment=8.0, provenance=bad,
        )



def test_artifact_hashes_are_canonical_and_content_sensitive():
    first = {"artifact_type": "MEMBER_LOAD", "member_id": "B1", "q": [1.0, 0.0]}
    reordered = {"q": [1.0, 0.0], "member_id": "B1", "artifact_type": "MEMBER_LOAD"}
    changed = {"artifact_type": "MEMBER_LOAD", "member_id": "B1", "q": [2.0, 0.0]}
    assert canonical_artifact_sha256(first) == canonical_artifact_sha256(reordered)
    assert canonical_artifact_sha256(first) != canonical_artifact_sha256(changed)


def test_provenance_factory_hashes_four_artifact_payloads():
    provenance = RecoveryProvenance.from_artifacts(
        model_artifact={"artifact_type": "ANALYSIS_MODEL", "solver": "OpenSeesPy"},
        geometry_artifact={"artifact_type": "MEMBER_GEOMETRY", "member_id": "B1", "length_m": 4.0},
        load_artifact={"artifact_type": "MEMBER_LOAD", "member_id": "B1", "q_kn_m": 1.0},
        end_actions_artifact={"artifact_type": "END_ACTIONS", "member_id": "B1", "vi": 4.0, "mi": 0.0, "vj": 0.0, "mj": 8.0},
        model_fingerprint_sha256="a" * 64,
        analysis_result_sha256="f" * 64,
        solver="OpenSeesPy",
        solver_version="3.8.0.0",
        member_id="B1",
        load_combination_id="LC-01",
        moment_component="LOCAL_MAJOR_AXIS_MX",
        units="N,m",
        local_axis_id="member-local-y-positive",
    )
    for digest in (
        provenance.model_artifact_sha256,
        provenance.model_fingerprint_sha256,
        provenance.geometry_sha256,
        provenance.load_sha256,
        provenance.end_actions_sha256,
        provenance.analysis_result_sha256,
    ):
        assert len(digest) == 64
        assert int(digest, 16) >= 0


def test_non_json_or_nonfinite_artifact_abstains():
    with pytest.raises(MomentEnvelopeAbstain, match="NOT_CANONICAL_JSON"):
        canonical_artifact_sha256({"q": float("nan")})
    with pytest.raises(MomentEnvelopeAbstain, match="NOT_CANONICAL_JSON"):
        canonical_artifact_sha256({"bad": object()})



def test_exact_profile_queries_and_f1_1_ordinates_for_uniform_cantilever():
    result = recover(
        [LoadInterval(0.0, 4.0, (1.0,))],
        v0=4.0, m0=0.0, vend=0.0, mend=8.0,
    )
    assert result.moment_at(1.0) == pytest.approx(3.5)
    assert result.moment_at(2.0) == pytest.approx(6.0)
    assert result.moment_at(3.0) == pytest.approx(7.5)
    assert result.moment_at(4.0) == pytest.approx(8.0)
    f1 = result.f1_1_segment_ordinates(0.0, 4.0)
    assert f1.m_max_abs == pytest.approx(8.0)
    assert f1.m_quarter_abs == pytest.approx(3.5)
    assert f1.m_midspan_abs == pytest.approx(6.0)
    assert f1.m_three_quarter_abs == pytest.approx(7.5)


def test_f1_1_subsegment_envelope_uses_interior_critical_points():
    result = recover(
        [LoadInterval(0.0, 4.0, (1.0,))],
        v0=4.0, m0=0.0, vend=0.0, mend=8.0,
    )
    f1 = result.f1_1_segment_ordinates(1.0, 3.0)
    assert f1.m_quarter_abs == pytest.approx(4.875)
    assert f1.m_midspan_abs == pytest.approx(6.0)
    assert f1.m_three_quarter_abs == pytest.approx(6.875)
    assert f1.m_max_abs == pytest.approx(7.5)


def test_moment_query_outside_member_abstains():
    result = recover(
        [LoadInterval(0.0, 4.0, (1.0,))],
        v0=4.0, m0=0.0, vend=0.0, mend=8.0,
    )
    with pytest.raises(MomentEnvelopeAbstain, match="OUTSIDE_MEMBER"):
        result.moment_at(4.01)


def test_provenance_requires_complete_solver_member_and_load_identity():
    from dataclasses import replace

    bad = replace(P, member_id=" ", load_combination_id="")
    with pytest.raises(MomentEnvelopeAbstain, match="PROVENANCE_IDENTITY_OR_UNITS_MISSING"):
        recover_continuous_moment_envelope(
            member_length=4.0,
            intervals=[LoadInterval(0.0, 4.0, (1.0,))],
            start_shear=4.0,
            start_moment=0.0,
            expected_end_shear=0.0,
            expected_end_moment=8.0,
            provenance=bad,
        )
