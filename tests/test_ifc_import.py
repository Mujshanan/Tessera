from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

pytest.importorskip("ifcopenshell")

import ifcopenshell
import ifcopenshell.util.element

from tessera_adapters.ifc_import import (
    ExtractionSummary, IfcImportError, import_ifc_file,
)


FIXTURE = Path(__file__).parent / "fixtures" / "ifc" / "building_structural.ifc"


def _import(path: Path):
    return import_ifc_file(
        path,
        project_id="BUILDING-001",
        model_id="STRUCTURAL-PHYSICAL-01",
        base_revision_id="R014",
        imported_by="test-suite",
        source_application="Bonsai",
    )


def test_minimal_ifc_fixture_imports_c01_into_staging_without_canonical_commit():
    batch = _import(FIXTURE)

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
    assert batch.summary.candidate_count == 1
    assert batch.summary.extracted_count == 1
    assert batch.summary.excluded_count == 0
    assert batch.summary.accounting_complete is True
    assert batch.summary.inventory_accepted is True
    assert imported.property_extraction_status == "SUCCEEDED_EMPTY"
    assert imported.property_extraction_exception is None


def test_import_rejects_non_ifc_and_missing_files(tmp_path):
    with pytest.raises(IfcImportError, match="IFC_STEP_FILE_REQUIRED"):
        _import(tmp_path / "model.txt")


def test_snapshot_hash_matches_the_exact_bytes_parsed(tmp_path, monkeypatch):
    source = tmp_path / "model.ifc"
    original_bytes = FIXTURE.read_bytes()
    source.write_bytes(original_bytes)
    parsed = {}
    original_open = ifcopenshell.open

    def recording_open(staged_path):
        parsed["bytes"] = Path(staged_path).read_bytes()
        return original_open(staged_path)

    monkeypatch.setattr(ifcopenshell, "open", recording_open)
    batch = _import(source)

    assert parsed["bytes"] == original_bytes
    assert batch.snapshot.source_file_sha256 == sha256(parsed["bytes"]).hexdigest()


def test_source_change_after_staging_does_not_change_parsed_snapshot(tmp_path, monkeypatch):
    source = tmp_path / "model.ifc"
    original_bytes = FIXTURE.read_bytes()
    source.write_bytes(original_bytes)
    parsed = {}
    original_open = ifcopenshell.open

    def mutate_source_then_parse_staged(staged_path):
        parsed["bytes"] = Path(staged_path).read_bytes()
        source.write_text("not the staged IFC source")
        return original_open(staged_path)

    monkeypatch.setattr(ifcopenshell, "open", mutate_source_then_parse_staged)
    batch = _import(source)

    assert source.read_text() == "not the staged IFC source"
    assert parsed["bytes"] == original_bytes
    assert batch.snapshot.source_file_sha256 == sha256(original_bytes).hexdigest()
    assert len(batch.objects) == 1


def test_missing_global_id_is_a_blocking_exception_and_not_silently_skipped(tmp_path):
    source = tmp_path / "missing-global-id.ifc"
    source.write_text(
        FIXTURE.read_text().replace(
            "IFCCOLUMN('2XQ$n5SLP5MBLyL44paFxT',$,'C01'",
            "IFCCOLUMN($,$,'C01'",
        )
    )

    batch = _import(source)

    assert batch.objects == ()
    assert batch.summary.candidate_count == 1
    assert batch.summary.extracted_count == 0
    assert batch.summary.excluded_count == 1
    assert batch.summary.accounting_complete is True
    assert batch.summary.inventory_accepted is False
    assert batch.summary.blocking_exception_count == 1
    exception = batch.exceptions[0]
    assert exception.code == "MISSING_GLOBAL_ID"
    assert exception.entity_type == "IfcColumn"
    assert exception.source_entity_id == "#1"
    assert exception.severity == "BLOCKING"


def test_duplicate_global_ids_exclude_all_conflicting_instances(tmp_path):
    source = tmp_path / "duplicate-global-id.ifc"
    source.write_text(
        FIXTURE.read_text().replace(
            "ENDSEC;\nEND-ISO-10303-21;",
            "#2=IFCCOLUMN('2XQ$n5SLP5MBLyL44paFxT',$,'C02',$,$,$,$,'C02',$);\n"
            "ENDSEC;\nEND-ISO-10303-21;",
        )
    )

    batch = _import(source)

    assert batch.objects == ()
    assert batch.summary.candidate_count == 2
    assert batch.summary.extracted_count == 0
    assert batch.summary.excluded_count == 2
    assert batch.summary.inventory_accepted is False
    assert batch.summary.blocking_exception_count == 2
    assert {item.code for item in batch.exceptions} == {"DUPLICATE_GLOBAL_ID"}
    assert {item.source_entity_id for item in batch.exceptions} == {"#1", "#2"}


def test_property_extraction_failure_is_not_reported_as_empty(tmp_path, monkeypatch):
    source = tmp_path / "property-failure.ifc"
    source.write_bytes(FIXTURE.read_bytes())

    def fail_property_extraction(*args, **kwargs):
        raise RuntimeError("synthetic property extraction failure")

    monkeypatch.setattr(
        ifcopenshell.util.element, "get_psets", fail_property_extraction
    )
    batch = _import(source)

    imported = batch.objects[0]
    assert imported.property_sets == {}
    assert imported.property_extraction_status == "FAILED"
    assert imported.property_extraction_exception == "RuntimeError"
    assert batch.summary.warning_count == 1
    assert batch.exceptions[0].code == "PROPERTY_SET_EXTRACTION_FAILED"
    assert batch.exceptions[0].severity == "WARNING"


def test_import_summary_accounts_for_every_candidate(tmp_path):
    source = tmp_path / "missing-global-id.ifc"
    source.write_text(
        FIXTURE.read_text().replace(
            "IFCCOLUMN('2XQ$n5SLP5MBLyL44paFxT',$,'C01'",
            "IFCCOLUMN($,$,'C01'",
        )
    )

    batch = _import(source)
    summary = batch.summary

    assert summary.candidate_count == (
        summary.extracted_count + summary.excluded_count
    )
    assert summary.accounting_complete is True
    assert summary.inventory_accepted is False


def test_extraction_summary_rejects_unaccounted_candidates():
    with pytest.raises(ValidationError, match="accounting_complete"):
        ExtractionSummary(
            candidate_count=2,
            extracted_count=1,
            excluded_count=0,
            blocking_exception_count=0,
            warning_count=0,
            accounting_complete=True,
            inventory_accepted=True,
        )


def test_extraction_summary_can_represent_incomplete_accounting_without_acceptance():
    summary = ExtractionSummary(
        candidate_count=2,
        extracted_count=1,
        excluded_count=0,
        blocking_exception_count=0,
        warning_count=0,
        accounting_complete=False,
        inventory_accepted=False,
    )

    assert summary.accounting_complete is False
    assert summary.inventory_accepted is False
