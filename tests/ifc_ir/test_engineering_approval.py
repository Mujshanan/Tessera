import pytest

from tessera_core.approval import (
    EngineeringApprovalRecord,
    verify_engineering_approval,
)


def record(**overrides):
    values = {
        "project_id": "PROJECT-01",
        "ir_sha256": "a" * 64,
        "source_revision": "REV-7",
        "engineer_id": "ENG-42",
        "approval_scope": "STRUCTURAL_MODEL_RELEASE",
        "issued_at": "2026-12-10T12:00:00Z",
        "key_id": "KEY-ENG-42",
        "signature": "detached-signature",
    }
    values.update(overrides)
    return EngineeringApprovalRecord(**values)


def verify(item, **overrides):
    args = {
        "expected_project_id": "PROJECT-01",
        "expected_ir_sha256": "a" * 64,
        "expected_source_revision": "REV-7",
        "required_scope": "STRUCTURAL_MODEL_RELEASE",
        "signature_verifier": lambda key_id, payload, signature: (
            key_id == "KEY-ENG-42"
            and payload == item.signing_payload()
            and signature == "detached-signature"
        ),
    }
    args.update(overrides)
    return verify_engineering_approval(item, **args)


def test_approval_requires_timezone_aware_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        record(issued_at="2026-12-10T12:00:00")


def test_approval_requires_sha256_digest():
    with pytest.raises(ValueError, match="SHA-256"):
        record(ir_sha256="not-a-hash")


@pytest.mark.parametrize(
    ("field", "expected", "reason"),
    [
        ("expected_project_id", "OTHER", "PROJECT_BINDING_MISMATCH"),
        ("expected_ir_sha256", "b" * 64, "IR_HASH_BINDING_MISMATCH"),
        ("expected_source_revision", "REV-8", "SOURCE_REVISION_BINDING_MISMATCH"),
        ("required_scope", "DESIGN_CHECK_ONLY", "APPROVAL_SCOPE_MISMATCH"),
    ],
)
def test_approval_rejects_context_binding_mismatch(field, expected, reason):
    result = verify(record(), **{field: expected})
    assert result.verified is False
    assert result.reason == reason


def test_approval_rejects_untrusted_signature_or_identity():
    item = record()
    result = verify_engineering_approval(
        item,
        expected_project_id="PROJECT-01",
        expected_ir_sha256="a" * 64,
        expected_source_revision="REV-7",
        required_scope="STRUCTURAL_MODEL_RELEASE",
        signature_verifier=lambda *_: False,
    )
    assert result.verified is False
    assert result.reason == "SIGNATURE_OR_IDENTITY_NOT_TRUSTED"


def test_approval_fails_closed_when_verifier_raises():
    item = record()
    result = verify_engineering_approval(
        item,
        expected_project_id="PROJECT-01",
        expected_ir_sha256="a" * 64,
        expected_source_revision="REV-7",
        required_scope="STRUCTURAL_MODEL_RELEASE",
        signature_verifier=lambda *_: (_ for _ in ()).throw(RuntimeError("offline")),
    )
    assert result.verified is False
    assert result.reason == "SIGNATURE_VERIFIER_ERROR"


def test_approval_accepts_only_trusted_hash_bound_record():
    result = verify(record())
    assert result.verified is True
    assert result.reason == "APPROVAL_VERIFIED"
