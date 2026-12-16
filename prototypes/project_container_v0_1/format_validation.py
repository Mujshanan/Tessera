"""Strict, dependency-free validation for the Tessera project export v0.1.

The JSON Schemas in /schemas are the published machine-readable contract.
This module enforces the same critical invariants at import boundaries.
"""
from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping
from pathlib import PurePosixPath
from typing import Any

FORMAT = "tessera-project"
FORMAT_VERSION = 1
SCHEMA_VERSION = 1
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_MANIFEST_KEYS = {"format", "format_version", "schema_version", "project_id", "name"}
_LOCK_KEYS = {"format", "format_version", "project_id", "state_sha256", "artifacts"}
_ARTIFACT_KEYS = {"path", "media_type", "sha256", "size_bytes"}


class ProjectFormatError(ValueError):
    """Raised when imported project metadata violates the published contract."""


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProjectFormatError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ProjectFormatError(f"non-finite JSON number is forbidden: {value}")


def strict_json_loads(data: str | bytes) -> Any:
    """Parse JSON while rejecting duplicate keys and NaN/Infinity values."""
    try:
        return json.loads(
            data,
            object_pairs_hook=_pairs_no_duplicates,
            parse_constant=_reject_constant,
        )
    except ProjectFormatError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProjectFormatError(f"invalid UTF-8 JSON: {exc}") from exc


def _require_object(value: Any, path: str, required: set[str]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ProjectFormatError(f"{path} must be a JSON object")
    keys = set(value)
    missing, unknown = required - keys, keys - required
    if missing:
        raise ProjectFormatError(f"{path} missing fields: {sorted(missing)}")
    if unknown:
        raise ProjectFormatError(f"{path} contains unknown fields: {sorted(unknown)}")
    return value


def _project_uuid(value: Any, path: str) -> str:
    if not isinstance(value, str):
        raise ProjectFormatError(f"{path} must be a UUID string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ProjectFormatError(f"{path} must be a valid UUID") from exc
    if str(parsed) != value:
        raise ProjectFormatError(f"{path} must use canonical lowercase UUID form")
    return value


def _sha256(value: Any, path: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ProjectFormatError(f"{path} must be a lowercase SHA-256 hex digest")
    return value


def validate_project_manifest(value: Any) -> dict[str, Any]:
    manifest = _require_object(value, "project.json", _MANIFEST_KEYS)
    if manifest["format"] != FORMAT:
        raise ProjectFormatError("project.json has an unsupported format")
    if type(manifest["format_version"]) is not int or manifest["format_version"] != FORMAT_VERSION:
        raise ProjectFormatError("project.json has an unsupported format_version")
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != SCHEMA_VERSION:
        raise ProjectFormatError("project.json has an unsupported schema_version")
    _project_uuid(manifest["project_id"], "project.json.project_id")
    if not isinstance(manifest["name"], str) or not manifest["name"].strip():
        raise ProjectFormatError("project.json.name must be a non-empty string")
    return dict(manifest)


def validate_project_lockfile(value: Any) -> dict[str, Any]:
    lock = _require_object(value, "manifest.lock", _LOCK_KEYS)
    if lock["format"] != FORMAT:
        raise ProjectFormatError("manifest.lock has an unsupported format")
    if type(lock["format_version"]) is not int or lock["format_version"] != FORMAT_VERSION:
        raise ProjectFormatError("manifest.lock has an unsupported format_version")
    _project_uuid(lock["project_id"], "manifest.lock.project_id")
    _sha256(lock["state_sha256"], "manifest.lock.state_sha256")
    artifacts = lock["artifacts"]
    if not isinstance(artifacts, list):
        raise ProjectFormatError("manifest.lock.artifacts must be an array")
    seen: set[str] = set()
    for index, item in enumerate(artifacts):
        path = f"manifest.lock.artifacts[{index}]"
        record = _require_object(item, path, _ARTIFACT_KEYS)
        artifact_path = record["path"]
        if not isinstance(artifact_path, str) or not artifact_path:
            raise ProjectFormatError(f"{path}.path must be a non-empty string")
        parsed = PurePosixPath(artifact_path)
        if (
            parsed.is_absolute()
            or "\\\\" in artifact_path
            or any(part in ("", ".", "..") for part in parsed.parts)
            or ":" in parsed.parts[0]
            or parsed.as_posix() != artifact_path
        ):
            raise ProjectFormatError(f"{path}.path is not a normalized project-relative path")
        if artifact_path in seen:
            raise ProjectFormatError(f"duplicate artifact path: {artifact_path}")
        seen.add(artifact_path)
        if not isinstance(record["media_type"], str) or not record["media_type"].strip():
            raise ProjectFormatError(f"{path}.media_type must be non-empty")
        _sha256(record["sha256"], f"{path}.sha256")
        if type(record["size_bytes"]) is not int or record["size_bytes"] < 0:
            raise ProjectFormatError(f"{path}.size_bytes must be a non-negative integer")
    return dict(lock)


def validate_project_export(project: Any, lock: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = validate_project_manifest(project)
    lockfile = validate_project_lockfile(lock)
    if manifest["project_id"] != lockfile["project_id"]:
        raise ProjectFormatError("project identity differs between project.json and manifest.lock")
    return manifest, lockfile
