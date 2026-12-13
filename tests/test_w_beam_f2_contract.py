import copy

import pytest
from pydantic import ValidationError

from tessera_core.w_beam_f2_contract import (
    WBeamF2Input,
    canonical_input_sha256,
)


HASH_A = "a" * 64
HASH_B = "b" * 64


def cb_evidence(**overrides):
    data = {
        "segment_id": "B-01-U1",
        "source_result_sha256": HASH_B,
        "unbraced_segment_start_m": 0.0,
        "unbraced_segment_end_m": 4.0,
        "m_max_abs_nm": 250e3,
        "m_quarter_abs_nm": 200e3,
        "m_midspan_abs_nm": 150e3,
        "m_three_quarter_abs_nm": 200e3,
        "derivation_method": "AISC_F1_1_FROM_ANALYSIS_MOMENT_DIAGRAM",
    }
    data.update(overrides)
    return data


def valid_input(**overrides):
    data = {
        "template_id": "w_beam_aisc360_f2",
        "template_version": "0.1.0",
        "code_edition": "AISC 360-22",
        "project_id": "PROJECT-01",
        "revision_id": "REV-01",
        "run_id": "RUN-01",
        "member_id": "B-01",
        "section_id": "W18X50",
        "section_catalog_record_id": "aisc-v16:W18X50:US",
        "catalog_manifest_sha256": HASH_A,
        "material_id": "A992",
        "material_standard": "ASTM A992/A992M",
        "material_grade": "50",
        "fy_pa": 50 * 6894757.293168,
        "elastic_modulus_pa": 29000 * 6894757.293168,
        "material_evidence": {
            "source_sha256": HASH_A,
            "description": "Accepted mill certificate for ASTM A992/A992M Grade 50.",
            "reviewer_disposition": "ACCEPTED",
        },
        "section_properties": {
            "shape_family": "W",
            "manufacturing_process": "ROLLED",
            "symmetry": "DOUBLY_SYMMETRIC",
            "is_modified": False,
            "bf_m": 7.50 * 0.0254,
            "tf_m": 0.570 * 0.0254,
            "tw_m": 0.355 * 0.0254,
            "d_m": 18.0 * 0.0254,
            "kdes_m": 0.972 * 0.0254,
            "ho_m": 17.4 * 0.0254,
            "Zx_m3": 101.0 * 0.0254**3,
            "Sx_m3": 88.9 * 0.0254**3,
            "ry_m": 1.65 * 0.0254,
            "Iy_m4": 40.1 * 0.0254**4,
            "Cw_m6": 3040.0 * 0.0254**6,
            "J_m4": 1.24 * 0.0254**4,
            "evidence": {
                "source_sha256": HASH_A,
                "description": "Illustrative section property record for contract tests only.",
                "reviewer_disposition": "ACCEPTED",
            },
        },
        "design_method": "LRFD",
        "bending_axis": "major_x",
        "unbraced_length_m": 4.0,
        "cb_moment_diagram": cb_evidence(),
        "mu_nm": 250e3,
        "ma_nm": None,
        "moment_diagram_evidence": {
            "source_sha256": HASH_B,
            "description": "Moment diagram from identified analysis run.",
            "reviewer_disposition": "ACCEPTED",
        },
        "restraint_evidence": {
            "source_sha256": HASH_A,
            "description": "Bracing and restraint assumptions recorded for review.",
            "reviewer_disposition": "ACCEPTED",
        },
        "analysis_identity": {
            "solver": "OpenSeesPy",
            "solver_version": "3.8.0.0",
            "model_fingerprint_sha256": HASH_A,
            "result_sha256": HASH_B,
            "load_combination_id": "LC-ULS-01",
        },
    }
    data.update(overrides)
    return data


def test_valid_lrfd_input_is_accepted_and_hash_is_stable():
    value = WBeamF2Input.model_validate(valid_input())
    assert value.design_method == "LRFD"
    assert value.cb_moment_diagram.cb_factor == pytest.approx(
        12.5 * 250e3 / (2.5 * 250e3 + 3 * 200e3 + 4 * 150e3 + 3 * 200e3)
    )
    assert len(canonical_input_sha256(value)) == 64
    assert canonical_input_sha256(value) == canonical_input_sha256(value)


def test_valid_asd_input_requires_ma_instead_of_mu():
    data = valid_input(
        design_method="ASD",
        cb_moment_diagram=cb_evidence(
            m_max_abs_nm=180e3,
            m_quarter_abs_nm=144e3,
            m_midspan_abs_nm=108e3,
            m_three_quarter_abs_nm=144e3,
        ),
        mu_nm=None,
        ma_nm=180e3,
    )
    value = WBeamF2Input.model_validate(data)
    assert value.design_method == "ASD"
    assert value.ma_nm == 180e3


@pytest.mark.parametrize(
    ("design_method", "mu_nm", "ma_nm"),
    [
        ("LRFD", 0.0, None),
        ("ASD", None, 0.0),
    ],
)
def test_zero_method_specific_demand_is_valid(design_method, mu_nm, ma_nm):
    value = WBeamF2Input.model_validate(
        valid_input(
            design_method=design_method,
            mu_nm=mu_nm,
            ma_nm=ma_nm,
            cb_moment_diagram=None if (mu_nm == 0.0 or ma_nm == 0.0) else cb_evidence(),
        )
    )
    assert (value.mu_nm if design_method == "LRFD" else value.ma_nm) == 0.0


@pytest.mark.parametrize(
    "patch",
    [
        {"design_method": "LRFD", "mu_nm": None, "ma_nm": 180e3},
        {"design_method": "ASD", "mu_nm": 250e3, "ma_nm": None},
        {"design_method": "ASD", "mu_nm": 250e3, "ma_nm": 180e3},
        {"design_method": "LRFD", "mu_nm": 250e3, "ma_nm": 180e3},
    ],
)
def test_design_method_and_demand_must_match(patch):
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(valid_input(**patch))


@pytest.mark.parametrize(
    "field,value",
    [
        ("catalog_manifest_sha256", "not-a-hash"),
        ("catalog_manifest_sha256", "A" * 64),
        ("unbraced_length_m", 0.0),
        ("unbraced_length_m", -1.0),
        ("fy_pa", float("inf")),
        ("elastic_modulus_pa", float("nan")),
        ("bending_axis", "minor_y"),
        ("code_edition", "AISC 360-16"),
        ("template_version", "9.9.9"),
        ("mu_nm", -1.0),
    ],
)
def test_invalid_identity_or_physical_values_are_rejected(field, value):
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(valid_input(**{field: value}))


def test_nonzero_demand_must_match_segment_moment_diagram_maximum():
    with pytest.raises(ValidationError, match="SEGMENT_DEMAND_MUST_MATCH_MOMENT_DIAGRAM_MAXIMUM"):
        WBeamF2Input.model_validate(
            valid_input(cb_moment_diagram=cb_evidence(m_max_abs_nm=200e3))
        )


def test_nonzero_demand_requires_cb_diagram_evidence():
    with pytest.raises(ValidationError, match="NONZERO_DEMAND_REQUIRES_Cb_DIAGRAM"):
        WBeamF2Input.model_validate(valid_input(cb_moment_diagram=None))


def test_cb_evidence_must_bind_to_the_analysis_result_hash():
    with pytest.raises(ValidationError, match="CB_DIAGRAM_HASH_MUST_MATCH_ANALYSIS_RESULT_HASH"):
        WBeamF2Input.model_validate(
            valid_input(cb_moment_diagram=cb_evidence(source_result_sha256=HASH_A))
        )


def test_cb_segment_length_must_match_design_unbraced_length():
    with pytest.raises(ValidationError, match="CB_SEGMENT_LENGTH_MUST_MATCH_UNBRACED_LENGTH"):
        WBeamF2Input.model_validate(
            valid_input(
                unbraced_length_m=5.0,
                cb_moment_diagram=cb_evidence(),
            )
        )


@pytest.mark.parametrize(
    "patch",
    [
        {"unbraced_segment_start_m": 4.0, "unbraced_segment_end_m": 4.0},
        {"m_max_abs_nm": 100e3},
        {"m_max_abs_nm": 0.0, "m_quarter_abs_nm": 0.0,
         "m_midspan_abs_nm": 0.0, "m_three_quarter_abs_nm": 0.0},
        {"source_result_sha256": "bad-hash"},
    ],
)
def test_invalid_cb_diagram_provenance_is_rejected(patch):
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(
            valid_input(cb_moment_diagram=cb_evidence(**patch))
        )


def test_non_w_shape_family_is_rejected():
    data = valid_input()
    data["section_properties"]["shape_family"] = "HSS"
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(data)


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(valid_input(untrusted_pass=True))


def test_hashes_must_be_lowercase_sha256():
    data = valid_input()
    data["analysis_identity"]["result_sha256"] = "G" * 64
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(data)


def test_unreviewed_source_evidence_is_representable_but_not_silently_accepted():
    data = valid_input()
    data["restraint_evidence"]["reviewer_disposition"] = "PENDING"
    value = WBeamF2Input.model_validate(data)
    assert value.restraint_evidence.reviewer_disposition == "PENDING"
    # Schema validity is not engineering admissibility. The downstream gate
    # must abstain until required evidence is accepted.


def test_input_is_immutable():
    value = WBeamF2Input.model_validate(valid_input())
    with pytest.raises(ValidationError):
        value.member_id = "B-02"


def test_canonical_hash_changes_when_run_identity_changes():
    first = WBeamF2Input.model_validate(valid_input())
    changed = copy.deepcopy(valid_input())
    changed["run_id"] = "RUN-02"
    second = WBeamF2Input.model_validate(changed)
    assert canonical_input_sha256(first) != canonical_input_sha256(second)


def test_canonical_hash_changes_when_catalog_identity_changes():
    first = WBeamF2Input.model_validate(valid_input())
    changed = valid_input(catalog_manifest_sha256=HASH_B)
    second = WBeamF2Input.model_validate(changed)
    assert canonical_input_sha256(first) != canonical_input_sha256(second)


def test_canonical_hash_changes_when_cb_evidence_changes():
    first = WBeamF2Input.model_validate(valid_input())
    changed = valid_input(cb_moment_diagram=cb_evidence(m_midspan_abs_nm=100e3))
    second = WBeamF2Input.model_validate(changed)
    assert canonical_input_sha256(first) != canonical_input_sha256(second)
