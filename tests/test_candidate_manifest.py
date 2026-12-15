import copy

import pytest

from tessera_core.candidate_manifest import (
    CandidateManifestError,
    create_candidate_manifest,
    evaluate_evidence_reuse,
    validate_candidate_manifest,
    verify_correct_reverify,
)


H = "a" * 64
H2 = "b" * 64


def manifest(**overrides):
    values = {
        "candidate_id": "TRUSS-M3",
        "candidate_version": "1.0.0",
        "project_id": "PROJECT-1",
        "revision_id": "REV-1",
        "revision_fingerprint": H,
        "design_basis_fingerprint": H,
        "input_fingerprint": H,
        "dependencies": [
            {"kind": "source", "identity": "src/solver.py", "version": "git:abc123", "sha256": H},
            {"kind": "solver", "identity": "OpenSeesPy", "version": "3.8.0.0", "sha256": H2},
        ],
    }
    values.update(overrides)
    return create_candidate_manifest(**values)


def test_manifest_is_canonical_and_order_independent():
    a = manifest()
    b = manifest(dependencies=list(reversed([
        {"kind": "source", "identity": "src/solver.py", "version": "git:abc123", "sha256": H},
        {"kind": "solver", "identity": "OpenSeesPy", "version": "3.8.0.0", "sha256": H2},
    ])))
    assert a == b
    assert validate_candidate_manifest(a) == a


def test_exact_candidate_and_dependency_closure_is_valid():
    a = manifest()
    assert evaluate_evidence_reuse(a, copy.deepcopy(a))["status"] == "VALID"


@pytest.mark.parametrize("field,value", [
    ("candidate_version", "1.0.1"),
    ("revision_id", "REV-2"),
    ("revision_fingerprint", H2),
    ("design_basis_fingerprint", H2),
    ("input_fingerprint", H2),
    ("dependencies", [
        {"kind": "source", "identity": "src/solver.py", "version": "git:def456", "sha256": H2},
        {"kind": "solver", "identity": "OpenSeesPy", "version": "3.8.0.0", "sha256": H2},
    ]),
])
def test_changed_candidate_or_dependency_is_stale(field, value):
    old = manifest()
    new = manifest(**{field: value})
    decision = evaluate_evidence_reuse(old, new)
    assert decision["status"] == "STALE"
    assert field in decision["changed_fields"]


def test_missing_invalid_or_different_candidate_identity_is_unknown():
    old = manifest()
    assert evaluate_evidence_reuse(old, None)["status"] == "UNKNOWN"
    tampered = copy.deepcopy(old)
    tampered["manifest_sha256"] = H2
    assert evaluate_evidence_reuse(old, tampered)["status"] == "UNKNOWN"
    other = manifest(candidate_id="OTHER")
    assert evaluate_evidence_reuse(old, other)["reason"] == "CANDIDATE_IDENTITY_MISMATCH"


def test_manifest_rejects_unknown_fields_duplicate_dependencies_and_bad_hashes():
    old = manifest()
    unknown = copy.deepcopy(old)
    unknown["trust_me"] = True
    with pytest.raises(CandidateManifestError):
        validate_candidate_manifest(unknown)
    # The constructor itself must reject duplicate dependency identities.
    with pytest.raises(CandidateManifestError):
        manifest(dependencies=[
            {"kind": "source", "identity": "src/a.py", "version": "1", "sha256": H},
            {"kind": "source", "identity": "src/a.py", "version": "2", "sha256": H2},
        ])
    with pytest.raises(CandidateManifestError):
        manifest(revision_fingerprint="not-a-hash")


def test_source_dependency_rejects_parent_traversal():
    with pytest.raises(CandidateManifestError):
        manifest(dependencies=[
            {"kind": "source", "identity": "../outside.py", "version": "1", "sha256": H}
        ])


def test_corrected_candidate_requires_reverification():
    old = manifest()
    corrected = manifest(input_fingerprint=H2)
    result = verify_correct_reverify(old, corrected)
    assert result["corrected_candidate_status"] == "STALE"
    assert result["requires_new_verification"] is True
    assert result["previous_evidence_reusable"] is False

def test_dependencies_size_limit():
    too_many = [
        {"kind": "source", "identity": f"src/f{i}.py", "version": "1", "sha256": H}
        for i in range(501)
    ]
    with pytest.raises(CandidateManifestError, match="exceeds limit"):
        create_candidate_manifest(
            candidate_id="C",
            candidate_version="1",
            project_id="P",
            revision_id="R",
            revision_fingerprint=H,
            design_basis_fingerprint=H,
            input_fingerprint=H,
            dependencies=too_many,
        )


def test_evaluate_returns_details_on_invalid_manifest():
    good = manifest()
    bad = copy.deepcopy(good)
    bad["manifest_sha256"] = "0" * 64
    decision = evaluate_evidence_reuse(good, bad)
    assert decision["status"] == "UNKNOWN"
    assert decision["reason"] == "MANIFEST_INVALID_OR_UNVERIFIABLE"
    assert "details" in decision
    assert "integrity" in decision["details"].lower() or "mismatch" in decision["details"].lower()


def test_schema_file_exists_and_is_valid_json():
    """Lightweight guard that the published schema stays parseable."""
    import json
    from pathlib import Path

    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "candidate-manifest-0.1.schema.json"
    assert schema_path.is_file()
    data = json.loads(schema_path.read_text(encoding="utf-8"))
    assert data["$id"].endswith("candidate-manifest-0.1.schema.json")
    assert "TESSERA-CANDIDATE-MANIFEST-0.1" in str(data)
