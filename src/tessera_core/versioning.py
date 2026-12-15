"""Transactional project revision store for Tessera.

Snapshots and revisions are immutable. Branch heads are mutable references updated
with optimistic concurrency checks. This is an initial local SQLite store, not a
distributed collaboration service.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
import uuid

from .execution_envelope import canonical_json as _canonical_envelope_json, verify_execution_envelope


SCHEMA_VERSION = 2


class ConcurrentUpdateError(RuntimeError):
    """Raised when a branch head changed since the caller read it."""


class RevisionNotFoundError(KeyError):
    pass


def _canonical_json(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )


def _validate_snapshot(snapshot):
    if not isinstance(snapshot, dict):
        raise TypeError("A project snapshot must be a mapping")
    objects = snapshot.get("objects", {})
    if not isinstance(objects, dict):
        raise TypeError("Snapshot 'objects' must be a mapping")
    if any(not isinstance(key, str) or not key for key in objects):
        raise ValueError("Snapshot object IDs must be non-empty strings")
    return snapshot


def snapshot_fingerprint(snapshot):
    _validate_snapshot(snapshot)
    return sha256(_canonical_json(snapshot).encode("utf-8")).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _diff_values(before, after, path=""):
    changes = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            child = f"{path}.{key}" if path else str(key)
            if key not in before:
                changes.append({"path": child, "kind": "added", "after": after[key]})
            elif key not in after:
                changes.append({"path": child, "kind": "removed", "before": before[key]})
            else:
                changes.extend(_diff_values(before[key], after[key], child))
    elif before != after:
        changes.append({"path": path, "kind": "modified", "before": before, "after": after})
    return changes


class ProjectVersionStore:
    """Immutable project snapshots, named branches, diffs and run/evidence links.

    The caller owns lifecycle and backup of the database file. Use one store
    instance per process initially; SQLite serializes write transactions.
    """

    def __init__(self, database_path=":memory:", connection=None):
        self.db = connection or sqlite3.connect(
            database_path, timeout=30, isolation_level=None
        )
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        if database_path != ":memory:" and connection is None:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
        self._migrate()

    def _migrate(self):
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema {version} is newer than supported {SCHEMA_VERSION}"
            )
        if version == 0:
            self.db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE projects (
                    project_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE revisions (
                    revision_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    parent_revision_id TEXT REFERENCES revisions(revision_id),
                    schema_version TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    snapshot_fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    author TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                CREATE INDEX revisions_project_idx
                    ON revisions(project_id, created_at);
                CREATE TABLE branches (
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    branch_name TEXT NOT NULL,
                    head_revision_id TEXT NOT NULL REFERENCES revisions(revision_id),
                    generation INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, branch_name)
                );
                CREATE TABLE executions (
                    execution_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    revision_id TEXT NOT NULL REFERENCES revisions(revision_id),
                    run_id TEXT NOT NULL,
                    model_fingerprint TEXT NOT NULL,
                    solver_fingerprint TEXT NOT NULL,
                    rules_fingerprint TEXT NOT NULL,
                    result_fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, run_id)
                );
                CREATE TABLE evidence_links (
                    evidence_id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL REFERENCES executions(execution_id),
                    evidence_fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE execution_envelopes (
                    execution_id TEXT PRIMARY KEY REFERENCES executions(execution_id),
                    envelope_json TEXT NOT NULL,
                    envelope_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TRIGGER execution_envelopes_no_update
                BEFORE UPDATE ON execution_envelopes BEGIN
                    SELECT RAISE(ABORT, 'execution envelopes are immutable');
                END;
                CREATE TRIGGER execution_envelopes_no_delete
                BEFORE DELETE ON execution_envelopes BEGIN
                    SELECT RAISE(ABORT, 'execution envelopes are immutable');
                END;
                CREATE TRIGGER revisions_no_update
                BEFORE UPDATE ON revisions BEGIN
                    SELECT RAISE(ABORT, 'revisions are immutable');
                END;
                CREATE TRIGGER revisions_no_delete
                BEFORE DELETE ON revisions BEGIN
                    SELECT RAISE(ABORT, 'revisions are immutable');
                END;
                CREATE TRIGGER executions_no_update
                BEFORE UPDATE ON executions BEGIN
                    SELECT RAISE(ABORT, 'executions are immutable');
                END;
                CREATE TRIGGER executions_no_delete
                BEFORE DELETE ON executions BEGIN
                    SELECT RAISE(ABORT, 'executions are immutable');
                END;
                CREATE TRIGGER evidence_no_update
                BEFORE UPDATE ON evidence_links BEGIN
                    SELECT RAISE(ABORT, 'evidence links are immutable');
                END;
                CREATE TRIGGER evidence_no_delete
                BEFORE DELETE ON evidence_links BEGIN
                    SELECT RAISE(ABORT, 'evidence links are immutable');
                END;
                PRAGMA user_version=2;
                COMMIT;
            """)
        elif version == 1:
            self.db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE execution_envelopes (
                    execution_id TEXT PRIMARY KEY REFERENCES executions(execution_id),
                    envelope_json TEXT NOT NULL,
                    envelope_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TRIGGER execution_envelopes_no_update
                BEFORE UPDATE ON execution_envelopes BEGIN
                    SELECT RAISE(ABORT, 'execution envelopes are immutable');
                END;
                CREATE TRIGGER execution_envelopes_no_delete
                BEFORE DELETE ON execution_envelopes BEGIN
                    SELECT RAISE(ABORT, 'execution envelopes are immutable');
                END;
                PRAGMA user_version=2;
                COMMIT;
            """)
        elif version != SCHEMA_VERSION:
            raise RuntimeError(f"No migration path from schema {version}")

    def close(self):
        self.db.close()

    def create_project(
        self, project_id, initial_snapshot, *, schema_version="1.0",
        branch="main", author="system", message="Initial project snapshot",
    ):
        if not project_id or not branch:
            raise ValueError("project_id and branch are required")
        _validate_snapshot(initial_snapshot)
        encoded = _canonical_json(initial_snapshot)
        fingerprint = snapshot_fingerprint(initial_snapshot)
        revision_id = str(uuid.uuid4())
        now = _now()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute(
                "INSERT INTO projects(project_id, created_at) VALUES (?,?)",
                (project_id, now),
            )
            self.db.execute(
                """INSERT INTO revisions
                (revision_id,project_id,parent_revision_id,schema_version,
                 snapshot_json,snapshot_fingerprint,created_at,author,message)
                VALUES (?,?,NULL,?,?,?,?,?,?)""",
                (revision_id, project_id, schema_version, encoded, fingerprint,
                 now, author, message),
            )
            self.db.execute(
                """INSERT INTO branches
                (project_id,branch_name,head_revision_id,generation,created_at)
                VALUES (?,?,?,0,?)""",
                (project_id, branch, revision_id, now),
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return revision_id

    def branch_head(self, project_id, branch="main"):
        row = self.db.execute(
            "SELECT head_revision_id,generation FROM branches "
            "WHERE project_id=? AND branch_name=?",
            (project_id, branch),
        ).fetchone()
        if row is None:
            raise KeyError(f"Unknown branch: {project_id}/{branch}")
        return {"revision_id": row["head_revision_id"], "generation": row["generation"]}

    def create_branch(self, project_id, branch, *, from_revision_id=None):
        if not branch:
            raise ValueError("branch name is required")
        if from_revision_id is None:
            from_revision_id = self.branch_head(project_id)["revision_id"]
        revision = self._revision_row(from_revision_id)
        if revision["project_id"] != project_id:
            raise ValueError("A branch must point to a revision in the same project")
        self.db.execute(
            """INSERT INTO branches
            (project_id,branch_name,head_revision_id,generation,created_at)
            VALUES (?,?,?,0,?)""",
            (project_id, branch, from_revision_id, _now()),
        )

    def commit_snapshot(
        self, project_id, snapshot, *, expected_head_revision_id,
        branch="main", schema_version="1.0", author="system", message="",
    ):
        _validate_snapshot(snapshot)
        encoded = _canonical_json(snapshot)
        fingerprint = snapshot_fingerprint(snapshot)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            head = self.db.execute(
                "SELECT head_revision_id,generation FROM branches "
                "WHERE project_id=? AND branch_name=?",
                (project_id, branch),
            ).fetchone()
            if head is None:
                raise KeyError(f"Unknown branch: {project_id}/{branch}")
            if head["head_revision_id"] != expected_head_revision_id:
                raise ConcurrentUpdateError(
                    f"Expected {expected_head_revision_id}, found {head['head_revision_id']}"
                )
            current = self._revision_row(head["head_revision_id"])
            if current["snapshot_fingerprint"] == fingerprint:
                self.db.commit()
                return current["revision_id"]
            revision_id = str(uuid.uuid4())
            now = _now()
            self.db.execute(
                """INSERT INTO revisions
                (revision_id,project_id,parent_revision_id,schema_version,
                 snapshot_json,snapshot_fingerprint,created_at,author,message)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (revision_id, project_id, head["head_revision_id"], schema_version,
                 encoded, fingerprint, now, author, message),
            )
            updated = self.db.execute(
                """UPDATE branches SET head_revision_id=?,generation=generation+1
                WHERE project_id=? AND branch_name=? AND generation=?
                  AND head_revision_id=?""",
                (revision_id, project_id, branch, head["generation"],
                 expected_head_revision_id),
            )
            if updated.rowcount != 1:
                raise ConcurrentUpdateError("Branch head changed during commit")
            self.db.commit()
            return revision_id
        except Exception:
            self.db.rollback()
            raise

    def restore_revision(
        self, project_id, source_revision_id, *, expected_head_revision_id,
        branch="main", author="system",
    ):
        source = self._revision_row(source_revision_id)
        if source["project_id"] != project_id:
            raise ValueError("Cannot restore a revision from another project")
        return self.commit_snapshot(
            project_id, json.loads(source["snapshot_json"]),
            expected_head_revision_id=expected_head_revision_id,
            branch=branch, schema_version=source["schema_version"],
            author=author, message=f"Restore snapshot from {source_revision_id}",
        )

    def history(self, project_id, branch="main"):
        """Return the branch ancestry from HEAD to its initial revision."""
        revision_id = self.branch_head(project_id, branch)["revision_id"]
        entries = []
        while revision_id is not None:
            row = self._revision_row(revision_id)
            if row["project_id"] != project_id:
                raise RuntimeError("Revision ancestry crossed project boundary")
            entries.append({
                "revision_id": row["revision_id"],
                "parent_revision_id": row["parent_revision_id"],
                "snapshot_fingerprint": row["snapshot_fingerprint"],
                "created_at": row["created_at"],
                "author": row["author"],
                "message": row["message"],
            })
            revision_id = row["parent_revision_id"]
        return entries

    def get_revision(self, revision_id):
        row = self._revision_row(revision_id)
        return {
            "revision_id": row["revision_id"],
            "project_id": row["project_id"],
            "parent_revision_id": row["parent_revision_id"],
            "schema_version": row["schema_version"],
            "snapshot": json.loads(row["snapshot_json"]),
            "snapshot_fingerprint": row["snapshot_fingerprint"],
            "created_at": row["created_at"],
            "author": row["author"],
            "message": row["message"],
        }

    def compare_revisions(self, before_revision_id, after_revision_id):
        before = self.get_revision(before_revision_id)
        after = self.get_revision(after_revision_id)
        if before["project_id"] != after["project_id"]:
            raise ValueError("Cannot compare revisions from different projects")
        a, b = before["snapshot"], after["snapshot"]
        a_objects, b_objects = a.get("objects", {}), b.get("objects", {})
        if not isinstance(a_objects, dict) or not isinstance(b_objects, dict):
            raise ValueError("Snapshot 'objects' must be a mapping")
        added = sorted(set(b_objects) - set(a_objects))
        removed = sorted(set(a_objects) - set(b_objects))
        modified = []
        for object_id in sorted(set(a_objects) & set(b_objects)):
            changes = _diff_values(a_objects[object_id], b_objects[object_id])
            if changes:
                modified.append({"object_id": object_id, "changes": changes})
        metadata_changes = _diff_values(
            {k: v for k, v in a.items() if k != "objects"},
            {k: v for k, v in b.items() if k != "objects"},
        )
        return {
            "before_revision_id": before_revision_id,
            "after_revision_id": after_revision_id,
            "added": added,
            "removed": removed,
            "modified": modified,
            "metadata_changes": metadata_changes,
        }

    def record_execution(
        self, *, project_id, revision_id, run_id, model_fingerprint,
        solver_fingerprint, rules_fingerprint, result_fingerprint,
    ):
        revision = self._revision_row(revision_id)
        if revision["project_id"] != project_id:
            raise ValueError("Execution revision belongs to another project")
        execution_id = str(uuid.uuid4())
        self.db.execute(
            """INSERT INTO executions
            (execution_id,project_id,revision_id,run_id,model_fingerprint,
             solver_fingerprint,rules_fingerprint,result_fingerprint,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (execution_id, project_id, revision_id, run_id, model_fingerprint,
             solver_fingerprint, rules_fingerprint, result_fingerprint, _now()),
        )
        return execution_id

    def attach_execution_envelope(self, execution_id, envelope):
        """Attach one immutable envelope to an existing execution record."""
        if not verify_execution_envelope(envelope):
            raise ValueError("Execution envelope is invalid or its integrity hash does not match")
        row = self.db.execute(
            """SELECT e.project_id,e.revision_id,r.snapshot_fingerprint
            FROM executions e JOIN revisions r ON r.revision_id=e.revision_id
            WHERE e.execution_id=?""",
            (execution_id,),
        ).fetchone()
        if row is None:
            raise KeyError(execution_id)
        if envelope["execution_id"] != execution_id:
            raise ValueError("Envelope execution_id does not match the execution record")
        if envelope["project_id"] != row["project_id"]:
            raise ValueError("Envelope project_id does not match the execution record")
        if envelope["revision_id"] != row["revision_id"]:
            raise ValueError("Envelope revision_id does not match the execution record")
        if envelope["revision_fingerprint"] != row["snapshot_fingerprint"]:
            raise ValueError("Envelope revision_fingerprint does not match the immutable revision")
        encoded = _canonical_envelope_json(dict(envelope))
        self.db.execute(
            """INSERT INTO execution_envelopes
            (execution_id,envelope_json,envelope_sha256,created_at)
            VALUES (?,?,?,?)""",
            (execution_id, encoded, envelope["integrity_sha256"], _now()),
        )
        return envelope["integrity_sha256"]

    def get_execution_envelope(self, execution_id):
        """Return the stored envelope after rechecking its integrity digest."""
        row = self.db.execute(
            "SELECT envelope_json,envelope_sha256 FROM execution_envelopes WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"No execution envelope for {execution_id}")
        envelope = json.loads(row["envelope_json"])
        if envelope.get("integrity_sha256") != row["envelope_sha256"] or not verify_execution_envelope(envelope):
            raise RuntimeError("Stored execution envelope failed integrity verification")
        return envelope

    def attach_evidence(self, execution_id, evidence_id, evidence_fingerprint):
        self.db.execute(
            """INSERT INTO evidence_links
            (evidence_id,execution_id,evidence_fingerprint,created_at)
            VALUES (?,?,?,?)""",
            (evidence_id, execution_id, evidence_fingerprint, _now()),
        )

    def execution_status(self, execution_id, *, branch="main"):
        row = self.db.execute(
            "SELECT project_id,revision_id,model_fingerprint,solver_fingerprint,"
            "rules_fingerprint,result_fingerprint FROM executions WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
        if row is None:
            raise KeyError(execution_id)
        head = self.branch_head(row["project_id"], branch)
        current = head["revision_id"] == row["revision_id"]
        evidence = self.db.execute(
            "SELECT evidence_id,evidence_fingerprint FROM evidence_links "
            "WHERE execution_id=? ORDER BY created_at",
            (execution_id,),
        ).fetchall()
        return {
            "status": "CURRENT" if current else "STALE",
            "reason": None if current else "BRANCH_HEAD_MOVED",
            "revision_id": row["revision_id"],
            "branch_head_revision_id": head["revision_id"],
            "model_fingerprint": row["model_fingerprint"],
            "solver_fingerprint": row["solver_fingerprint"],
            "rules_fingerprint": row["rules_fingerprint"],
            "result_fingerprint": row["result_fingerprint"],
            "evidence": [dict(item) for item in evidence],
        }

    def _revision_row(self, revision_id):
        row = self.db.execute(
            "SELECT * FROM revisions WHERE revision_id=?", (revision_id,)
        ).fetchone()
        if row is None:
            raise RevisionNotFoundError(revision_id)
        return row
