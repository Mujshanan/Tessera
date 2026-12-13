import hashlib
import json

import pytest

from tessera_core.w_beam_f2_analysis import (
    MemberSegmentDesignResult,
    MomentDiagramAdapterError,
    aggregate_member_segment_results,
    extract_segment_moment_envelope,
)
from tessera_core.w_beam_f2_contract import AnalysisIdentity


HASH_A = "a" * 64
HASH_B = "b" * 64


def identity():
    return AnalysisIdentity(
        solver="OpenSeesPy",
        solver_version="3.8.0.0",
        model_fingerprint_sha256=HASH_A,
        result_sha256=HASH_B,
        load_combination_id="LC-01",
    )


def normalized_bytes():
    return json.dumps(
        {
            "schema_version": "tessera.member_moment_diagram.v1",
            "producer_adapter_id": "openseespy-normalized-moment-export",
            "producer_adapter_version": "0.1.0",
            "source_result_sha256": HASH_B,
            "solver": "OpenSeesPy",
            "solver_version": "3.8.0.0",
            "model_fingerprint_sha256": HASH_A,
            "load_combination_id": "LC-01",
            "member_id": "B-01",
            "moment_component": "LOCAL_MAJOR_AXIS_MX",
            "interpolation": "PIECEWISE_LINEAR",
            "stations": [
                {"x_m": 0.0, "mx_nm": 0.0},
                {"x_m": 1.0, "mx_nm": 100.0},
                {"x_m": 2.0, "mx_nm": -50.0},
                {"x_m": 3.0, "mx_nm": 100.0},
                {"x_m": 4.0, "mx_nm": 0.0},
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def extract(raw=None, **kwargs):
    raw = normalized_bytes() if raw is None else raw
    return extract_segment_moment_envelope(
        raw,
        expected_adapter_artifact_sha256=hashlib.sha256(raw).hexdigest(),
        analysis_identity=identity(),
        member_id="B-01",
        segment_id="B-01-U1",
        segment_start_m=0.0,
        segment_end_m=4.0,
        **kwargs,
    )


def test_extracts_quarter_points_and_full_piecewise_linear_envelope():
    result = extract()
    assert result.m_max_abs_nm == pytest.approx(100.0)
    assert result.m_quarter_abs_nm == pytest.approx(100.0)
    assert result.m_midspan_abs_nm == pytest.approx(50.0)
    assert result.m_three_quarter_abs_nm == pytest.approx(100.0)
    assert result.cb_evidence is not None
    assert result.cb_evidence.cb_factor == pytest.approx(12.5 * 100 / (250 + 300 + 200 + 300))


def test_internal_station_peak_is_included_in_mmax():
    result = extract()
    assert result.m_max_abs_nm >= max(
        result.m_quarter_abs_nm,
        result.m_midspan_abs_nm,
        result.m_three_quarter_abs_nm,
    )


def test_adapter_artifact_hash_mismatch_abstains():
    raw = normalized_bytes()
    with pytest.raises(MomentDiagramAdapterError, match="ADAPTER_ARTIFACT_HASH_MISMATCH"):
        extract_segment_moment_envelope(
            raw,
            expected_adapter_artifact_sha256="c" * 64,
            analysis_identity=identity(),
            member_id="B-01",
            segment_id="U1",
            segment_start_m=0.0,
            segment_end_m=4.0,
        )


def test_wrong_analysis_identity_abstains():
    raw = normalized_bytes().replace(b'"LC-01"', b'"LC-02"')
    with pytest.raises(MomentDiagramAdapterError, match="ANALYSIS_RESULT_IDENTITY_MISMATCH"):
        extract(raw)


def test_segment_outside_exported_domain_abstains():
    with pytest.raises(MomentDiagramAdapterError, match="SEGMENT_OUTSIDE_MOMENT_DIAGRAM_DOMAIN"):
        extract_segment_moment_envelope(
            normalized_bytes(),
            expected_adapter_artifact_sha256=hashlib.sha256(normalized_bytes()).hexdigest(),
            analysis_identity=identity(),
            member_id="B-01",
            segment_id="U1",
            segment_start_m=0.0,
            segment_end_m=5.0,
        )


def test_unknown_interpolation_scheme_abstains():
    raw = normalized_bytes().replace(b'"PIECEWISE_LINEAR"', b'"UNSPECIFIED"')
    with pytest.raises(MomentDiagramAdapterError, match="NORMALIZED_MOMENT_DIAGRAM_INVALID"):
        extract(raw)


def segment(segment_id, start, end, demand, capacity):
    return MemberSegmentDesignResult(
        member_id="B-01",
        segment_id=segment_id,
        start_m=start,
        end_m=end,
        required_moment_nm=demand,
        available_moment_nm=capacity,
        demand_capacity_ratio=demand / capacity,
        ltb_branch="INELASTIC_LTB_F2_2",
        input_sha256=HASH_A,
        analysis_identity_sha256=HASH_B,
        catalog_manifest_sha256=HASH_A,
        section_id="W18X50",
        material_id="A992",
        design_method="LRFD",
    )


def test_member_aggregation_requires_complete_coverage_and_selects_governing():
    result = aggregate_member_segment_results(
        member_id="B-01",
        member_start_m=0.0,
        member_end_m=10.0,
        segments=[
            segment("U2", 5.0, 10.0, 80.0, 100.0),
            segment("U1", 0.0, 5.0, 90.0, 100.0),
        ],
    )
    assert result.segment_count == 2
    assert result.segment_ids_in_order == ("U1", "U2")
    assert result.governing_segment_id == "U1"
    assert result.governing_demand_capacity_ratio == pytest.approx(0.9)
    assert result.analysis_identity_sha256 == HASH_B
    assert result.catalog_manifest_sha256 == HASH_A
    assert result.design_method == "LRFD"
    assert len(result.aggregation_input_sha256) == 64
    assert result.aggregation_status == "AGGREGATED_PENDING_INDEPENDENT_VERIFICATION"


@pytest.mark.parametrize(
    "segments",
    [
        [segment("U1", 0.0, 4.0, 1.0, 2.0), segment("U2", 5.0, 10.0, 1.0, 2.0)],
        [segment("U1", 0.0, 6.0, 1.0, 2.0), segment("U2", 5.0, 10.0, 1.0, 2.0)],
        [segment("U1", 1.0, 10.0, 1.0, 2.0)],
    ],
)
def test_member_aggregation_rejects_gaps_overlaps_or_missing_end_coverage(segments):
    with pytest.raises(ValueError, match="UNBRACED_SEGMENTS_HAVE_GAP_OR_OVERLAP|UNBRACED_SEGMENTS_DO_NOT_COVER_MEMBER_SPAN"):
        aggregate_member_segment_results(
            member_id="B-01",
            member_start_m=0.0,
            member_end_m=10.0,
            segments=segments,
        )


def test_member_aggregation_rejects_tampered_dcr():
    bad = MemberSegmentDesignResult(
        member_id="B-01",
        segment_id="U1",
        start_m=0.0,
        end_m=10.0,
        required_moment_nm=90.0,
        available_moment_nm=100.0,
        demand_capacity_ratio=0.5,
        ltb_branch="INELASTIC_LTB_F2_2",
        input_sha256=HASH_A,
        analysis_identity_sha256=HASH_B,
        catalog_manifest_sha256=HASH_A,
        section_id="W18X50",
        material_id="A992",
        design_method="LRFD",
    )
    with pytest.raises(ValueError, match="SEGMENT_DCR_DOES_NOT_MATCH_DEMAND_AND_CAPACITY"):
        aggregate_member_segment_results(
            member_id="B-01",
            member_start_m=0.0,
            member_end_m=10.0,
            segments=[bad],
        )



def test_member_aggregation_rejects_mixed_analysis_or_design_identity():
    first = segment("U1", 0.0, 5.0, 90.0, 100.0)
    second = MemberSegmentDesignResult(
        member_id="B-01",
        segment_id="U2",
        start_m=5.0,
        end_m=10.0,
        required_moment_nm=80.0,
        available_moment_nm=100.0,
        demand_capacity_ratio=0.8,
        ltb_branch="INELASTIC_LTB_F2_2",
        input_sha256=HASH_A,
        analysis_identity_sha256="c" * 64,
        catalog_manifest_sha256=HASH_A,
        section_id="W18X50",
        material_id="A992",
        design_method="LRFD",
    )
    with pytest.raises(ValueError, match="SEGMENT_DESIGN_IDENTITY_MISMATCH"):
        aggregate_member_segment_results(
            member_id="B-01",
            member_start_m=0.0,
            member_end_m=10.0,
            segments=[first, second],
        )
