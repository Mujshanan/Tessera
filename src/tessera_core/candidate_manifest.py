"""Candidate-bound provenance and evidence-reuse decisions.

The module consumes a dependency closure produced by a trusted static scanner.
It does not scan source files, execute solvers, or implement CAL. Tessera uses
this contract to decide whether existing evidence is reusable for an exact
candidate identity and dependency closure.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re
from pathlib import PurePosixPath


SCHEMA_ID = "TESSERA-CANDIDATE-MANIFEST-0.1"
MAX_DEPENDENCIES = 500
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ALLOWED_DEPENDENCY_KINDS = {
    "source", "package", "solver", "ruleset", "adapter", "schema", "configuration"
}
_REQUIRED_TOP_LEVEL = {
    "schema_id", "candidate_id", "candidate_version", "project_id",
    "revision_id", "revision_fingerprint", "design_basis_fingerprint",
    "input_fingerprint", "dependencies", "dependency_closure_status",
}


class CandidateManifestError(ValueError):
    """Candidate manifest is malformed or internally inconsistent."""


def canonical_json(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )


def canonical_sha256(value: object) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _require_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CandidateManifestError(f"{field} must be a non-empty string")
    return value


def _require_digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise CandidateManifestError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _validate_dependency(item: object) -> dict:
    if not isinstance(item, dict) or set(item) != {
        "kind", "identity", "version", "sha256"
    }:
        raise CandidateManifestError(
            "Each dependency must contain exactly kind, identity, version and sha256"
        )
    kind = _require_text(item["kind"], "dependency.kind")
    if kind not in _ALLOWED_DEPENDENCY_KINDS:
        raise CandidateManifestError(f"Unsupported dependency kind: {kind}")
    identity = _require_text(item["identity"], "dependency.identity")
    version = _require_text(item["version"], "dependency.version")
    digest = _require_digest(item["sha256"], "dependency.sha256")
    # Source identities are repository-relative paths, never absolute paths or
    # parent traversals. Other dependency identities are package/tool IDs.
    if kind == "source":
        path = PurePosixPath(identity)
        if path.is_absolute() or ".." in path.parts or str(path) != identity:
            raise CandidateManifestError("source dependency identity must be a normalized relative path")
    return {"kind": kind, "identity": identity, "version": version, "sha256": digest}


def _validate_dependencies(dependencies: object) -> list[dict]:
    if not isinstance(dependencies, list):
        raise CandidateManifestError("dependencies must be a list")
    if len(dependencies) > MAX_DEPENDENCIES:
        raise CandidateManifestError(
            f"dependencies list exceeds limit of {MAX_DEPENDENCIES}"
        )
    normalized = [_validate_dependency(item) for item in dependencies]
    keys = [(d["kind"], d["identity"]) for d in normalized]
    if len(keys) != len(set(keys)):
        raise CandidateManifestError("Duplicate dependency identity")
    if normalized != sorted(normalized, key=lambda d: (d["kind"], d["identity"])):
        raise CandidateManifestError("dependencies must be canonically sorted")
    return normalized


def _manifest_payload(manifest: dict) -> dict:
    return {key: value for key, value in manifest.items() if key != "manifest_sha256"}


def validate_candidate_manifest(manifest: object, *, verify_integrity: bool = True) -> dict:
    if not isinstance(manifest, dict):
        raise CandidateManifestError("Candidate manifest must be an object")
    if set(manifest) != _REQUIRED_TOP_LEVEL | {"manifest_sha256"}:
        raise CandidateManifestError("Candidate manifest has missing or unknown fields")
    if manifest["schema_id"] != SCHEMA_ID:
        raise CandidateManifestError("Unsupported candidate manifest schema")
    for field in (
        "candidate_id", "candidate_version", "project_id", "revision_id"
    ):
        _require_text(manifest[field], field)
    for field in (
        "revision_fingerprint", "design_basis_fingerprint", "input_fingerprint"
    ):
        _require_digest(manifest[field], field)
    if manifest["dependency_closure_status"] != "COMPLETE":
        raise CandidateManifestError("Only COMPLETE dependency closures can be manifested")
    _validate_dependencies(manifest["dependencies"])
    _require_digest(manifest["manifest_sha256"], "manifest_sha256")
    if verify_integrity and canonical_sha256(_manifest_payload(manifest)) != manifest["manifest_sha256"]:
        raise CandidateManifestError("Candidate manifest integrity mismatch")
    return deepcopy(manifest)


def create_candidate_manifest(
    *,
    candidate_id: str,
    candidate_version: str,
    project_id: str,
    revision_id: str,
    revision_fingerprint: str,
    design_basis_fingerprint: str,
    input_fingerprint: str,
    dependencies: list[dict],
) -> dict:
    if not isinstance(dependencies, list):
        raise CandidateManifestError("dependencies must be a list")
    if len(dependencies) > MAX_DEPENDENCIES:
        raise CandidateManifestError(
            f"dependencies list exceeds limit of {MAX_DEPENDENCIES}"
        )
    normalized = [_validate_dependency(item) for item in dependencies]
    normalized.sort(key=lambda d: (d["kind"], d["identity"]))
    normalized = _validate_dependencies(normalized)
    payload = {
        "schema_id": SCHEMA_ID,
        "candidate_id": _require_text(candidate_id, "candidate_id"),
        "candidate_version": _require_text(candidate_version, "candidate_version"),
        "project_id": _require_text(project_id, "project_id"),
        "revision_id": _require_text(revision_id, "revision_id"),
        "revision_fingerprint": _require_digest(revision_fingerprint, "revision_fingerprint"),
        "design_basis_fingerprint": _require_digest(design_basis_fingerprint, "design_basis_fingerprint"),
        "input_fingerprint": _require_digest(input_fingerprint, "input_fingerprint"),
        "dependencies": normalized,
        "dependency_closure_status": "COMPLETE",
    }
    manifest = {**payload, "manifest_sha256": canonical_sha256(payload)}
    return validate_candidate_manifest(manifest)


def evaluate_evidence_reuse(
    recorded_manifest: object | None,
    current_manifest: object | None,
) -> dict:
    """Return VALID, STALE or UNKNOWN with explicit fail-closed reasons.

    UNKNOWN means identity or provenance cannot be established. STALE means
    both manifests are valid and identify the same candidate, but a bound
    revision, design input or dependency has changed.
    """
    if recorded_manifest is None or current_manifest is None:
        return {"status": "UNKNOWN", "reason": "MANIFEST_MISSING"}
    try:
        recorded = validate_candidate_manifest(recorded_manifest)
        current = validate_candidate_manifest(current_manifest)
    except (CandidateManifestError, TypeError) as exc:
        return {
            "status": "UNKNOWN",
            "reason": "MANIFEST_INVALID_OR_UNVERIFIABLE",
            "details": str(exc),
        }

    if recorded["candidate_id"] != current["candidate_id"]:
        return {"status": "UNKNOWN", "reason": "CANDIDATE_IDENTITY_MISMATCH"}
    comparable = (
        "candidate_version", "project_id", "revision_id",
        "revision_fingerprint", "design_basis_fingerprint", "input_fingerprint",
        "dependencies", "dependency_closure_status",
    )
    changed = [field for field in comparable if recorded[field] != current[field]]
    if changed:
        return {
            "status": "STALE",
            "reason": "CANDIDATE_OR_DEPENDENCY_CHANGED",
            "changed_fields": changed,
        }
    return {
        "status": "VALID",
        "reason": "EXACT_CANDIDATE_AND_DEPENDENCY_CLOSURE_MATCH",
        "manifest_sha256": current["manifest_sha256"],
    }


def verify_correct_reverify(
    previous_manifest: object,
    corrected_manifest: object,
) -> dict:
    """Evaluate the corrected candidate; never carry forward the old PASS."""
    decision = evaluate_evidence_reuse(previous_manifest, corrected_manifest)
    return {
        "previous_evidence_reusable": decision["status"] == "VALID",
        "corrected_candidate_status": decision["status"],
        "decision": decision,
        "requires_new_verification": decision["status"] != "VALID",
    }
