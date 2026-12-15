"""Immutable binding between execution records and CandidateManifest provenance.

This is an additive SQLite lifecycle store. Legacy executions remain valid
historical records but have no manifest binding and therefore yield UNKNOWN
for candidate-bound evidence reuse.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from .candidate_manifest import (
    CandidateManifestError,
    canonical_json,
    evaluate_evidence_reuse,
    validate_candidate_manifest,
)


class CandidateManifestBindingError(ValueError):
    """A manifest cannot be bound to the selected immutable execution."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CandidateManifestLifecycle:
    """Persist manifests and immutable execution-to-manifest hash bindings."""

    def __init__(self, connection: sqlite3.Connection):
        self.db = connection
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        # Separate additive migration metadata avoids changing ProjectVersionStore's
        # PRAGMA user_version and colliding with its execution-envelope migration.
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS candidate_manifest_store_meta (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                schema_version INTEGER NOT NULL
            );
            INSERT OR IGNORE INTO candidate_manifest_store_meta(singleton, schema_version)
                VALUES (1, 1);
            CREATE TABLE IF NOT EXISTS candidate_manifests (
                manifest_sha256 TEXT PRIMARY KEY,
                manifest_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS execution_candidate_manifests (
                execution_id TEXT PRIMARY KEY REFERENCES executions(execution_id),
                manifest_sha256 TEXT NOT NULL REFERENCES candidate_manifests(manifest_sha256),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS execution_candidate_binding_receipts (
                execution_id TEXT PRIMARY KEY REFERENCES executions(execution_id),
                receipt_json TEXT NOT NULL,
                binding_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS execution_candidate_binding_receipts_no_update
            BEFORE UPDATE ON execution_candidate_binding_receipts BEGIN
                SELECT RAISE(ABORT, 'execution candidate binding receipts are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS execution_candidate_binding_receipts_no_delete
            BEFORE DELETE ON execution_candidate_binding_receipts BEGIN
                SELECT RAISE(ABORT, 'execution candidate binding receipts are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS candidate_manifests_no_update
            BEFORE UPDATE ON candidate_manifests BEGIN
                SELECT RAISE(ABORT, 'candidate manifests are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS candidate_manifests_no_delete
            BEFORE DELETE ON candidate_manifests BEGIN
                SELECT RAISE(ABORT, 'candidate manifests are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS execution_candidate_manifests_no_update
            BEFORE UPDATE ON execution_candidate_manifests BEGIN
                SELECT RAISE(ABORT, 'execution manifest bindings are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS execution_candidate_manifests_no_delete
            BEFORE DELETE ON execution_candidate_manifests BEGIN
                SELECT RAISE(ABORT, 'execution manifest bindings are immutable');
            END;
        """)
        version = self.db.execute(
            "SELECT schema_version FROM candidate_manifest_store_meta WHERE singleton=1"
        ).fetchone()[0]
        if version != 1:
            raise RuntimeError(f"Unsupported candidate manifest store schema: {version}")

    def bind_execution(self, execution_id: str, manifest: Any) -> str:
        """Atomically persist a validated manifest and bind its hash to an execution."""
        try:
            validated = validate_candidate_manifest(manifest)
        except (CandidateManifestError, TypeError) as exc:
            raise CandidateManifestBindingError("Candidate manifest is invalid") from exc

        row = self.db.execute(
            """SELECT e.project_id, e.revision_id, r.snapshot_fingerprint
               FROM executions e JOIN revisions r ON r.revision_id=e.revision_id
               WHERE e.execution_id=?""",
            (execution_id,),
        ).fetchone()
        if row is None:
            raise KeyError(execution_id)
        expected = {
            "project_id": row["project_id"],
            "revision_id": row["revision_id"],
            "revision_fingerprint": row["snapshot_fingerprint"],
        }
        mismatches = [
            key for key, value in expected.items() if validated[key] != value
        ]
        if mismatches:
            raise CandidateManifestBindingError(
                "Manifest does not match immutable execution revision: "
                + ", ".join(mismatches)
            )

        manifest_hash = validated["manifest_sha256"]
        encoded = canonical_json(validated)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            existing = self.db.execute(
                "SELECT manifest_json FROM candidate_manifests WHERE manifest_sha256=?",
                (manifest_hash,),
            ).fetchone()
            if existing is None:
                self.db.execute(
                    "INSERT INTO candidate_manifests(manifest_sha256,manifest_json,created_at) "
                    "VALUES (?,?,?)",
                    (manifest_hash, encoded, _now()),
                )
            elif existing["manifest_json"] != encoded:
                raise CandidateManifestBindingError(
                    "Manifest digest is already associated with different content"
                )

            binding = self.db.execute(
                "SELECT manifest_sha256 FROM execution_candidate_manifests WHERE execution_id=?",
                (execution_id,),
            ).fetchone()
            if binding is not None:
                if binding["manifest_sha256"] != manifest_hash:
                    raise CandidateManifestBindingError(
                        "Execution already has a different immutable manifest binding"
                    )
                self.db.commit()
                return manifest_hash

            self.db.execute(
                """INSERT INTO execution_candidate_manifests
                   (execution_id,manifest_sha256,created_at) VALUES (?,?,?)""",
                (execution_id, manifest_hash, _now()),
            )
            self.db.commit()
            return manifest_hash
        except Exception:
            self.db.rollback()
            raise

    def recorded_manifest(self, execution_id: str) -> dict:
        """Return BOUND plus manifest, or UNKNOWN when provenance is absent/invalid."""
        row = self.db.execute(
            """SELECT m.manifest_json, b.manifest_sha256, e.project_id, e.revision_id,
                      r.snapshot_fingerprint
               FROM executions e
               JOIN execution_candidate_manifests b ON b.execution_id=e.execution_id
               JOIN candidate_manifests m ON m.manifest_sha256=b.manifest_sha256
               JOIN revisions r ON r.revision_id=e.revision_id
               WHERE e.execution_id=?""",
            (execution_id,),
        ).fetchone()
        if row is None:
            return {"status": "UNKNOWN", "reason": "MANIFEST_BINDING_MISSING"}
        try:
            manifest = validate_candidate_manifest(json.loads(row["manifest_json"]))
        except (ValueError, TypeError, json.JSONDecodeError):
            return {"status": "UNKNOWN", "reason": "MANIFEST_INVALID_OR_UNVERIFIABLE"}
        if manifest["manifest_sha256"] != row["manifest_sha256"]:
            return {"status": "UNKNOWN", "reason": "MANIFEST_HASH_MISMATCH"}
        if (
            manifest["project_id"] != row["project_id"]
            or manifest["revision_id"] != row["revision_id"]
            or manifest["revision_fingerprint"] != row["snapshot_fingerprint"]
        ):
            return {"status": "UNKNOWN", "reason": "EXECUTION_REVISION_BINDING_MISMATCH"}
        return {
            "status": "BOUND",
            "reason": "IMMUTABLE_EXECUTION_MANIFEST_BINDING_VALID",
            "manifest_sha256": row["manifest_sha256"],
            "manifest": manifest,
        }

    def bind_execution_candidate(self, execution_id: str, envelope: Any) -> dict:
        """Create and persist one immutable envelope-to-manifest binding receipt."""
        from .execution_candidate_binding import create_execution_candidate_binding

        receipt = create_execution_candidate_binding(envelope, self)
        if receipt.get("execution_id") != execution_id:
            raise CandidateManifestBindingError(
                "Envelope execution_id does not match requested receipt execution"
            )
        encoded = canonical_json(receipt)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            existing = self.db.execute(
                "SELECT receipt_json,binding_sha256 FROM execution_candidate_binding_receipts WHERE execution_id=?",
                (execution_id,),
            ).fetchone()
            if existing is not None:
                if existing["receipt_json"] != encoded or existing["binding_sha256"] != receipt["binding_sha256"]:
                    raise CandidateManifestBindingError(
                        "Execution already has a different immutable binding receipt"
                    )
                self.db.commit()
                return receipt
            self.db.execute(
                """INSERT INTO execution_candidate_binding_receipts
                   (execution_id,receipt_json,binding_sha256,created_at)
                   VALUES (?,?,?,?)""",
                (execution_id, encoded, receipt["binding_sha256"], _now()),
            )
            self.db.commit()
            return receipt
        except Exception:
            self.db.rollback()
            raise

    def recorded_execution_candidate_binding(self, execution_id: str, envelope: Any) -> dict:
        """Verify persisted receipt against the supplied stored envelope and manifest."""
        from .execution_candidate_binding import verify_execution_candidate_binding

        row = self.db.execute(
            """SELECT receipt_json,binding_sha256
               FROM execution_candidate_binding_receipts WHERE execution_id=?""",
            (execution_id,),
        ).fetchone()
        if row is None:
            return {"status": "UNKNOWN", "reason": "BINDING_RECEIPT_MISSING"}
        try:
            receipt = json.loads(row["receipt_json"])
        except (TypeError, json.JSONDecodeError):
            return {"status": "UNKNOWN", "reason": "BINDING_RECEIPT_UNREADABLE"}
        if receipt.get("binding_sha256") != row["binding_sha256"]:
            return {"status": "UNKNOWN", "reason": "BINDING_RECEIPT_STORAGE_HASH_MISMATCH"}
        result = verify_execution_candidate_binding(receipt, envelope, self)
        if result.get("status") != "BOUND":
            return result
        if receipt.get("execution_id") != execution_id:
            return {"status": "UNKNOWN", "reason": "BINDING_EXECUTION_ID_MISMATCH"}
        return {**result, "receipt": receipt}

    def evaluate_reuse(self, execution_id: str, current_manifest: Any) -> dict:
        """Evaluate reuse only for successful, envelope-backed executions."""
        recorded = self.recorded_manifest(execution_id)
        if recorded["status"] != "BOUND":
            return {"status": "UNKNOWN", "reason": recorded["reason"]}
        from .execution_envelope import verify_execution_envelope
        try:
            envelope = self._load_execution_envelope(execution_id)
        except (KeyError, RuntimeError, ValueError):
            return {"status": "UNKNOWN", "reason": "EXECUTION_ENVELOPE_MISSING_OR_INVALID"}
        if not verify_execution_envelope(envelope):
            return {"status": "UNKNOWN", "reason": "EXECUTION_ENVELOPE_MISSING_OR_INVALID"}
        if envelope["execution_status"] != "SUCCEEDED":
            return {"status": "UNKNOWN", "reason": "EXECUTION_NOT_SUCCESSFUL"}
        return evaluate_evidence_reuse(recorded["manifest"], current_manifest)

    def _load_execution_envelope(self, execution_id: str) -> dict:
        row = self.db.execute(
            "SELECT envelope_json,envelope_sha256 FROM execution_envelopes WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
        if row is None:
            raise KeyError(execution_id)
        envelope = json.loads(row["envelope_json"])
        if envelope.get("integrity_sha256") != row["envelope_sha256"]:
            raise RuntimeError("Stored execution envelope hash mismatch")
        return envelope
