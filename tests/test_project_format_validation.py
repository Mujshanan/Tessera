from __future__ import annotations

import copy
import uuid

import pytest

from prototypes.project_container_v0_1.format_validation import (
    ProjectFormatError,
    strict_json_loads,
    validate_project_export,
    validate_project_lockfile,
    validate_project_manifest,
)

PROJECT_ID = str(uuid.uuid4())
MANIFEST = {
    "format": "tessera-project",
    "format_version": 1,
    "schema_version": 1,
    "project_id": PROJECT_ID,
    "name": "Structural project",
}
LOCK = {
    "format": "tessera-project",
    "format_version": 1,
    "project_id": PROJECT_ID,
    "state_sha256": "a" * 64,
    "artifacts": [
        {
            "path": "model/input.json",
            "media_type": "application/json",
            "sha256": "b" * 64,
            "size_bytes": 0,
        }
    ],
}


def test_valid_export_contract():
    manifest, lock = validate_project_export(MANIFEST, LOCK)
    assert manifest["project_id"] == lock["project_id"] == PROJECT_ID


@pytest.mark.parametrize("field,value", [
    ("format", "other"),
    ("format_version", True),
    ("schema_version", 2),
    ("project_id", "not-a-uuid"),
    ("name", "  "),
])
def test_invalid_manifest_fields_rejected(field, value):
    candidate = copy.deepcopy(MANIFEST)
    candidate[field] = value
    with pytest.raises(ProjectFormatError):
        validate_project_manifest(candidate)


def test_unknown_and_missing_manifest_fields_rejected():
    candidate = {**MANIFEST, "unreviewed": True}
    with pytest.raises(ProjectFormatError):
        validate_project_manifest(candidate)
    candidate = dict(MANIFEST)
    del candidate["name"]
    with pytest.raises(ProjectFormatError):
        validate_project_manifest(candidate)


@pytest.mark.parametrize("path", [
    "../escape", "/absolute", "C:/drive", "a\\b", "a/../b", "./a", "a//b",
])
def test_unsafe_artifact_paths_rejected(path):
    candidate = copy.deepcopy(LOCK)
    candidate["artifacts"][0]["path"] = path
    with pytest.raises(ProjectFormatError):
        validate_project_lockfile(candidate)


def test_duplicate_artifact_paths_rejected():
    candidate = copy.deepcopy(LOCK)
    candidate["artifacts"].append(copy.deepcopy(candidate["artifacts"][0]))
    with pytest.raises(ProjectFormatError):
        validate_project_lockfile(candidate)


@pytest.mark.parametrize("field,value", [
    ("state_sha256", "xyz"),
    ("format_version", 1.0),
])
def test_invalid_lockfile_fields_rejected(field, value):
    candidate = copy.deepcopy(LOCK)
    candidate[field] = value
    with pytest.raises(ProjectFormatError):
        validate_project_lockfile(candidate)


def test_artifact_size_rejects_bool_and_negative():
    for size in (True, -1, 1.5):
        candidate = copy.deepcopy(LOCK)
        candidate["artifacts"][0]["size_bytes"] = size
        with pytest.raises(ProjectFormatError):
            validate_project_lockfile(candidate)


def test_manifest_and_lock_identity_must_match():
    other = copy.deepcopy(LOCK)
    other["project_id"] = str(uuid.uuid4())
    with pytest.raises(ProjectFormatError):
        validate_project_export(MANIFEST, other)


@pytest.mark.parametrize("payload", [
    '{"x":1,"x":2}',
    '{"x":NaN}',
    '{"x":Infinity}',
])
def test_strict_json_rejects_duplicate_keys_and_nonfinite_numbers(payload):
    with pytest.raises(ProjectFormatError):
        strict_json_loads(payload)


def test_strict_json_accepts_valid_json():
    assert strict_json_loads('{"x":1}') == {"x": 1}
