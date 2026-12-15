"""Contract tests for the isolated Tessera project-container prototype."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from prototypes.project_container_v0_1.project_container import (
    ProjectFormatError,
    add_artifact,
    create_project,
    export_directory,
    import_directory,
    verify_project,
)


def test_round_trip_preserves_identity_and_canonical_state(tmp_path: Path) -> None:
    original = create_project(tmp_path / "original.tessera", "Bridge model")
    add_artifact(original, "model/input.json", b'{"span_m":12}')
    add_artifact(original, "reports/summary.md", b"# Initial report")
    before = verify_project(original)

    exported = export_directory(original, tmp_path / "exported")
    imported = import_directory(exported, tmp_path / "roundtrip.tessera")
    after = verify_project(imported)

    assert before["project_id"] == after["project_id"]
    assert before["state_sha256"] == after["state_sha256"]
    assert after["artifact_count"] == 2


def test_tampered_artifact_is_rejected(tmp_path: Path) -> None:
    project = create_project(tmp_path / "source.tessera", "Tamper test")
    add_artifact(project, "model.bin", b"original")
    exported = export_directory(project, tmp_path / "export")
    (exported / "artifacts" / "model.bin").write_bytes(b"tampered")

    with pytest.raises(ProjectFormatError, match="hash mismatch"):
        import_directory(exported, tmp_path / "bad.tessera")


def test_path_traversal_is_rejected(tmp_path: Path) -> None:
    project = create_project(tmp_path / "unsafe.tessera", "Path test")
    with pytest.raises(ProjectFormatError, match="unsafe artifact path"):
        add_artifact(project, "../outside.txt", b"no")


def test_existing_export_target_is_not_overwritten(tmp_path: Path) -> None:
    project = create_project(tmp_path / "source.tessera", "No overwrite")
    target = tmp_path / "existing"
    target.mkdir()
    with pytest.raises(FileExistsError):
        export_directory(project, target)


def test_corrupt_database_artifact_is_detected(tmp_path: Path) -> None:
    project = create_project(tmp_path / "corrupt.tessera", "Integrity")
    add_artifact(project, "a.bin", b"valid")
    import sqlite3

    con = sqlite3.connect(project)
    con.execute("UPDATE artifacts SET payload = ? WHERE path = ?", (b"broken", "a.bin"))
    con.commit()
    con.close()
    with pytest.raises(ProjectFormatError, match="integrity failure"):
        verify_project(project)


def test_symlinked_artifact_is_rejected(tmp_path: Path) -> None:
    project = create_project(tmp_path / "source.tessera", "Symlink test")
    add_artifact(project, "model.bin", b"payload")
    exported = export_directory(project, tmp_path / "export")
    artifact = exported / "artifacts" / "model.bin"
    artifact.unlink()
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"payload")
    artifact.symlink_to(outside)

    with pytest.raises(ProjectFormatError, match="symlink artifact path"):
        import_directory(exported, tmp_path / "symlink.tessera")
