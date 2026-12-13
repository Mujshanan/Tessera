import copy

import pytest
from pydantic import ValidationError

from tessera_core.w_beam_f2_contract import (
    WBeamF2Input,
    canonical_input_sha256,
)


HASH_A = "a" * 64
HASH_B = "b" * 64


def valid_input(**overrides):
    data = {
        "template_id": "w_beam_aisc360_f2",
        "template_version": "0.1.0",
        "code_edition": "AISC 360-22",
        "project_id": "PROJECT-01",
        "revision_id": "REV-01",
        "run_id": "RUN-01",
        "member_id": "B-01",
        "section_id": "W14X90",
        "section_catalog_record_id": "aisc-v16:W14X90:US",
        "catalog_manifest_sha256": HASH_A,
        "material_id": "A992",
        "fy_pa": 345e6,
        "elastic_modulus_pa": 200e9,
        "design_method": "LRFD",
        "bending_axis": "major_x",
        "unbraced_length_m": 4.0,
        "cb": 1.0,
        "mu_nm": 250e3,
        "ma_nm": None,
        "moment_diagram_evidence": {
            "source_sha256": HASH_A,
            "description": "Moment diagram from identified analysis run.",
            "reviewer_disposition": "ACCEPTED",
        },
        "restraint_evidence": {
            "source_sha256": HASH_B,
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
    assert len(canonical_input_sha256(value)) == 64
    assert canonical_input_sha256(value) == canonical_input_sha256(value)


def test_valid_asd_input_requires_ma_instead_of_mu():
    data = valid_input(
        design_method="ASD",
        mu_nm=None,
        ma_nm=180e3,
    )
    value = WBeamF2Input.model_validate(data)
    assert value.design_method == "ASD"
    assert value.ma_nm == 180e3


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
        ("cb", 0.0),
        ("fy_pa", float("inf")),
        ("elastic_modulus_pa", float("nan")),
        ("bending_axis", "minor_y"),
        ("code_edition", "AISC 360-16"),
        ("template_version", "9.9.9"),
    ],
)
def test_invalid_identity_or_physical_values_are_rejected(field, value):
    with pytest.raises(ValidationError):
        WBeamF2Input.model_validate(valid_input(**{field: value}))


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
