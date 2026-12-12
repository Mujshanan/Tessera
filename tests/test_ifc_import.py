from pathlib import Path

import pytest

pytest.importorskip("ifcopenshell")

from tessera_adapters.ifc_import import IfcImportError, import_ifc_file


FIXTURE = Path(__file__).parent / "fixtures" / "ifc" / "building_structural.ifc"


def test_minimal_ifc_fixture_imports_c01_into_staging_without_canonical_commit():
    batch = import_ifc_file(
        FIXTURE,
        project_id="BUILDING-001",
        model_id="STRUCTURAL-PHYSICAL-01",
        base_revision_id="R014",
        imported_by="test-suite",
        source_application="Bonsai",
    )

    assert batch.snapshot.application == "IFC"
    assert batch.snapshot.source_schema == "IFC4"
    assert len(batch.snapshot.source_file_sha256) == 64
    assert len(batch.objects) == 1

    imported = batch.objects[0]
    assert imported.object_type == "IfcColumn"
    assert imported.name == "C01"
    assert imported.representation.native_object_id == "2XQ$n5SLP5MBLyL44paFxT"
    assert imported.representation.source_snapshot_id == batch.snapshot.id
    assert imported.representation.observed_against_revision_id == "R014"
    assert not hasattr(imported, "engineering_object_id")
    assert batch.snapshot.base_revision_id == "R014"


def test_import_rejects_non_ifc_and_missing_files(tmp_path):
    with pytest.raises(IfcImportError, match="IFC_STEP_FILE_REQUIRED"):
        import_ifc_file(
            tmp_path / "model.txt",
            project_id="P1",
            model_id="M1",
            base_revision_id="R1",
            imported_by="test",
        )
