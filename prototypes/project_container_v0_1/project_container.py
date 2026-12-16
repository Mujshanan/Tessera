"""Experimental single-file Tessera project container (v0.1).

Standard-library only. This is a prototype, not a production persistence layer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path, PurePosixPath
from typing import Any

try:  # Package import in tests; direct-module import in the prototype CLI.
    from .format_validation import strict_json_loads, validate_project_export
except ImportError:  # pragma: no cover - exercised by the documented CLI entrypoint
    from format_validation import strict_json_loads, validate_project_export

FORMAT = "tessera-project"
FORMAT_VERSION = 1
SCHEMA_VERSION = 1


class ProjectFormatError(ValueError):
    """Raised when a project file or directory violates the v0.1 contract."""


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_artifact_path(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or "\\" in value
        or any(part in ("", ".", "..") for part in path.parts)
        or ":" in path.parts[0]
    ):
        raise ProjectFormatError(f"unsafe artifact path: {value!r}")
    return path.as_posix()


def _connect(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _schema(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS project_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS artifacts (
            path TEXT PRIMARY KEY,
            media_type TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            payload BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS revisions (
            revision INTEGER PRIMARY KEY AUTOINCREMENT,
            parent_revision INTEGER,
            state_sha256 TEXT NOT NULL,
            created_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(parent_revision) REFERENCES revisions(revision)
        );
        """
    )


def _meta(con: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in con.execute(
        "SELECT key, value FROM project_meta"
    )}


def _state(con: sqlite3.Connection) -> dict[str, Any]:
    meta = _meta(con)
    artifacts = [
        {
            "path": row["path"],
            "media_type": row["media_type"],
            "sha256": row["sha256"],
            "size_bytes": row["size_bytes"],
        }
        for row in con.execute(
            "SELECT path, media_type, sha256, size_bytes FROM artifacts ORDER BY path"
        )
    ]
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "project_id": meta["project_id"],
        "name": meta["name"],
        "artifacts": artifacts,
    }


def _state_hash(con: sqlite3.Connection) -> str:
    return _sha256(_canonical_json(_state(con)))


def _record_revision(con: sqlite3.Connection) -> int:
    parent = con.execute(
        "SELECT revision FROM revisions ORDER BY revision DESC LIMIT 1"
    ).fetchone()
    cursor = con.execute(
        "INSERT INTO revisions(parent_revision, state_sha256) VALUES (?, ?)",
        (parent["revision"] if parent else None, _state_hash(con)),
    )
    return int(cursor.lastrowid)


def create_project(path: str | Path, name: str, project_id: str | None = None) -> Path:
    target = Path(path)
    if target.suffix != ".tessera":
        raise ProjectFormatError("canonical project filename must end in .tessera")
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    pid = str(uuid.UUID(project_id)) if project_id else str(uuid.uuid4())
    con = sqlite3.connect(target)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys = ON")
        _schema(con)
        con.executemany(
            "INSERT INTO project_meta(key, value) VALUES (?, ?)",
            [
                ("format", FORMAT),
                ("format_version", str(FORMAT_VERSION)),
                ("schema_version", str(SCHEMA_VERSION)),
                ("project_id", pid),
                ("name", name),
            ],
        )
        _record_revision(con)
        con.commit()
    except Exception:
        con.close()
        target.unlink(missing_ok=True)
        raise
    con.close()
    return target


def add_artifact(
    project_file: str | Path,
    artifact_path: str,
    payload: bytes,
    media_type: str = "application/octet-stream",
) -> None:
    safe_path = _safe_artifact_path(artifact_path)
    con = _connect(Path(project_file))
    try:
        meta = _meta(con)
        if meta.get("format") != FORMAT:
            raise ProjectFormatError("not a Tessera project database")
        digest = _sha256(payload)
        with con:
            con.execute(
                """INSERT INTO artifacts(path, media_type, sha256, size_bytes, payload)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(path) DO UPDATE SET
                     media_type=excluded.media_type,
                     sha256=excluded.sha256,
                     size_bytes=excluded.size_bytes,
                     payload=excluded.payload""",
                (safe_path, media_type, digest, len(payload), sqlite3.Binary(payload)),
            )
            _record_revision(con)
    finally:
        con.close()


def verify_project(project_file: str | Path) -> dict[str, Any]:
    con = _connect(Path(project_file))
    try:
        meta = _meta(con)
        if (
            meta.get("format") != FORMAT
            or meta.get("format_version") != str(FORMAT_VERSION)
            or meta.get("schema_version") != str(SCHEMA_VERSION)
        ):
            raise ProjectFormatError("unsupported or invalid Tessera format metadata")
        checked = 0
        for row in con.execute("SELECT path, sha256, size_bytes, payload FROM artifacts"):
            payload = bytes(row["payload"])
            if _safe_artifact_path(row["path"]) != row["path"]:
                raise ProjectFormatError(f"non-canonical artifact path: {row['path']}")
            if len(payload) != row["size_bytes"] or _sha256(payload) != row["sha256"]:
                raise ProjectFormatError(f"artifact integrity failure: {row['path']}")
            checked += 1
        latest = con.execute(
            "SELECT revision, state_sha256 FROM revisions ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        current_hash = _state_hash(con)
        if latest is None or latest["state_sha256"] != current_hash:
            raise ProjectFormatError("current project state does not match latest revision")
        return {
            "project_id": meta["project_id"],
            "name": meta["name"],
            "artifact_count": checked,
            "state_sha256": current_hash,
            "latest_revision": latest["revision"],
            "valid": True,
        }
    finally:
        con.close()


def export_directory(project_file: str | Path, destination: str | Path) -> Path:
    verify_project(project_file)
    con = _connect(Path(project_file))
    target = Path(destination)
    if target.exists():
        raise FileExistsError(target)
    staging = target.with_name(target.name + ".staging-" + uuid.uuid4().hex)
    try:
        staging.mkdir(parents=True)
        state = _state(con)
        for row in con.execute(
            "SELECT path, payload FROM artifacts ORDER BY path"
        ):
            relative = _safe_artifact_path(row["path"])
            output = staging / "artifacts" / Path(*PurePosixPath(relative).parts)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(bytes(row["payload"]))
        (staging / "project.json").write_bytes(_canonical_json({
            key: value for key, value in state.items() if key != "artifacts"
        }) + b"\n")
        lock = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "project_id": state["project_id"],
            "state_sha256": _sha256(_canonical_json(state)),
            "artifacts": state["artifacts"],
        }
        (staging / "manifest.lock").write_bytes(_canonical_json(lock) + b"\n")
        staging.rename(target)
        return target
    except Exception:
        if staging.exists():
            import shutil
            shutil.rmtree(staging)
        raise
    finally:
        con.close()


def import_directory(source: str | Path, project_file: str | Path) -> Path:
    root = Path(source)
    target = Path(project_file)
    if target.suffix != ".tessera":
        raise ProjectFormatError("target filename must end in .tessera")
    if target.exists():
        raise FileExistsError(target)
    project = strict_json_loads((root / "project.json").read_bytes())
    lock = strict_json_loads((root / "manifest.lock").read_bytes())
    validate_project_export(project, lock)
    if (
        project.get("format") != FORMAT
        or project.get("format_version") != FORMAT_VERSION
        or project.get("schema_version") != SCHEMA_VERSION
        or lock.get("format") != FORMAT
        or lock.get("format_version") != FORMAT_VERSION
        or project.get("project_id") != lock.get("project_id")
    ):
        raise ProjectFormatError("project metadata and lockfile are incompatible")
    records = lock.get("artifacts")
    if not isinstance(records, list):
        raise ProjectFormatError("manifest artifact list is invalid")
    state = {
        **project,
        "artifacts": records,
    }
    if _sha256(_canonical_json(state)) != lock.get("state_sha256"):
        raise ProjectFormatError("manifest state hash mismatch")
    validated: list[tuple[str, str, bytes]] = []
    seen: set[str] = set()
    for record in records:
        relative = _safe_artifact_path(record["path"])
        if relative in seen:
            raise ProjectFormatError(f"duplicate artifact path: {relative}")
        seen.add(relative)
        root_resolved = root.resolve()
        artifacts_root = root / "artifacts"
        file_path = artifacts_root / Path(*PurePosixPath(relative).parts)
        # Reject symlinks at every level, not only the final path component.
        cursor = artifacts_root
        if cursor.is_symlink():
            raise ProjectFormatError("artifacts root must not be a symlink")
        for part in PurePosixPath(relative).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ProjectFormatError(f"symlink artifact path is not allowed: {relative}")
        try:
            file_path.resolve().relative_to(root_resolved)
        except ValueError as exc:
            raise ProjectFormatError(f"artifact escapes export root: {relative}") from exc
        if not file_path.is_file():
            raise ProjectFormatError(f"missing or unsafe artifact: {relative}")
        payload = file_path.read_bytes()
        if (
            len(payload) != record["size_bytes"]
            or _sha256(payload) != record["sha256"]
        ):
            raise ProjectFormatError(f"artifact hash mismatch: {relative}")
        validated.append((relative, record["media_type"], payload))
    create_project(target, project["name"], project["project_id"])
    try:
        for relative, media_type, payload in validated:
            add_artifact(target, relative, payload, media_type)
        result = verify_project(target)
        if result["state_sha256"] != lock["state_sha256"]:
            raise ProjectFormatError("re-imported canonical state differs from export")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("project_file")
    create.add_argument("name")
    add = commands.add_parser("add")
    add.add_argument("project_file")
    add.add_argument("artifact_path")
    add.add_argument("--media-type", default="application/octet-stream")
    export = commands.add_parser("export")
    export.add_argument("project_file")
    export.add_argument("directory")
    verify = commands.add_parser("verify")
    verify.add_argument("project_file")
    imp = commands.add_parser("import")
    imp.add_argument("directory")
    imp.add_argument("project_file")
    args = parser.parse_args()
    if args.command == "create":
        print(create_project(args.project_file, args.name))
    elif args.command == "add":
        add_artifact(args.project_file, args.artifact_path, sys.stdin.buffer.read(), args.media_type)
    elif args.command == "export":
        print(export_directory(args.project_file, args.directory))
    elif args.command == "verify":
        print(json.dumps(verify_project(args.project_file), indent=2))
    elif args.command == "import":
        print(import_directory(args.directory, args.project_file))


if __name__ == "__main__":
    _main()
