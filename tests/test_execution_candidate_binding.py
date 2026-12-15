import pytest

from tessera_core.candidate_manifest import create_candidate_manifest
from tessera_core.candidate_manifest_lifecycle import CandidateManifestLifecycle
from tessera_core.execution_candidate_binding import (
    create_execution_candidate_binding,
    verify_execution_candidate_binding,
)
from tessera_core.execution_envelope import (
    SCHEMA_ID as ENVELOPE_SCHEMA_ID,
    create_execution_envelope,
)
from tessera_core.versioning import ProjectVersionStore


def _setup(bound=True):
    store = ProjectVersionStore()
    revision = store.create_project("PROJECT-1", {"schema": "TEST-0.1", "objects": {}})
    revision_fingerprint = store.get_revision(revision)["snapshot_fingerprint"]
    execution_id = store.record_execution(
        project_id="PROJECT-1", revision_id=revision, run_id="RUN-1",
        model_fingerprint="model", solver_fingerprint="solver",
        rules_fingerprint="rules", result_fingerprint="result",
    )
    lifecycle = CandidateManifestLifecycle(store.db)
    manifest = create_candidate_manifest(
        candidate_id="TRUSS-1", candidate_version="0.1.0",
        project_id="PROJECT-1", revision_id=revision,
        revision_fingerprint=revision_fingerprint,
        design_basis_fingerprint="1" * 64, input_fingerprint="2" * 64,
        dependencies=[{
            "kind": "solver", "identity": "openseespy",
            "version": "3.8.0.0", "sha256": "3" * 64,
        }],
    )
    if bound:
        lifecycle.bind_execution(execution_id, manifest)
    envelope = create_execution_envelope(
        schema=ENVELOPE_SCHEMA_ID, execution_id=execution_id,
        project_id="PROJECT-1", revision_id=revision,
        revision_fingerprint=revision_fingerprint,
        graph_id="GRAPH-1", graph_fingerprint="4" * 64,
        node_implementations=[{
            "node_id": "solve", "type_id": "structural.solve",
            "type_version": "1.0.0", "implementation_ref": "solver@1.0.0",
        }],
        input_hash="5" * 64, output_hash="6" * 64,
        environment={"runtime": "CPython 3.12", "platform": "linux"},
        started_at="2026-12-15T08:00:00+00:00",
        completed_at="2026-12-15T08:00:01+00:00",
        execution_status="SUCCEEDED", cal_verdict="PASS",
        cal_evidence_refs=["CAL-EVIDENCE-1"],
    )
    return lifecycle, manifest, envelope


def test_receipt_binds_valid_envelope_to_exact_manifest():
    lifecycle, manifest, envelope = _setup()
    receipt = create_execution_candidate_binding(envelope, lifecycle)
    result = verify_execution_candidate_binding(receipt, envelope, lifecycle)
    assert result["status"] == "BOUND"
    assert result["candidate_manifest_sha256"] == manifest["manifest_sha256"]


def test_missing_legacy_manifest_cannot_create_receipt():
    lifecycle, _, envelope = _setup(bound=False)
    with pytest.raises(ValueError, match="UNKNOWN"):
        create_execution_candidate_binding(envelope, lifecycle)


def test_tampered_envelope_and_tampered_receipt_fail_closed():
    lifecycle, _, envelope = _setup()
    receipt = create_execution_candidate_binding(envelope, lifecycle)
    changed_envelope = dict(envelope)
    changed_envelope["project_id"] = "OTHER"
    assert verify_execution_candidate_binding(
        receipt, changed_envelope, lifecycle
    )["status"] == "UNKNOWN"

    changed_receipt = dict(receipt)
    changed_receipt["candidate_manifest_sha256"] = "f" * 64
    assert verify_execution_candidate_binding(
        changed_receipt, envelope, lifecycle
    )["reason"] == "BINDING_RECEIPT_INVALID"


def test_receipt_cannot_be_replayed_against_another_execution():
    lifecycle, _, envelope = _setup()
    receipt = create_execution_candidate_binding(envelope, lifecycle)
    other = dict(envelope)
    other["execution_id"] = "OTHER-EXECUTION"
    assert verify_execution_candidate_binding(
        receipt, other, lifecycle
    )["status"] == "UNKNOWN"


def test_manifest_binding_mismatch_is_rejected_before_receipt_creation():
    lifecycle, _, envelope = _setup()
    wrong_revision = dict(envelope)
    wrong_revision["revision_id"] = "OTHER-REVISION"
    from tessera_core.execution_envelope import canonical_sha256
    payload = {k: v for k, v in wrong_revision.items() if k != "integrity_sha256"}
    wrong_revision["integrity_sha256"] = canonical_sha256(payload)
    with pytest.raises(ValueError, match="disagree"):
        create_execution_candidate_binding(wrong_revision, lifecycle)


def test_binding_receipt_rejects_unknown_fields_even_with_recomputed_digest():
    from tessera_core.execution_candidate_binding import canonical_sha256

    lifecycle, _, envelope = _setup()
    receipt = create_execution_candidate_binding(envelope, lifecycle)
    altered = dict(receipt)
    altered["unreviewed"] = True
    payload = {key: value for key, value in altered.items() if key != "binding_sha256"}
    altered["binding_sha256"] = canonical_sha256(payload)
    result = verify_execution_candidate_binding(altered, envelope, lifecycle)
    assert result == {
        "status": "UNKNOWN",
        "reason": "BINDING_RECEIPT_FIELDS_INVALID",
    }
