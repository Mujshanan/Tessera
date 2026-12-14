import hashlib
import json

import pytest
from openpyxl import Workbook

from tessera_core.catalog_extraction import (
    CatalogExtractionError,
    extract_mapped_shape_record,
)


def _fixture(tmp_path):
    workbook_path = tmp_path / "aisc-shapes-database-v16.0.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Database v16.0"
    ws.append(["AISC_Manual_Label", "bf (in)", "bf (mm)", "tf (in)", "tf (mm)"])
    ws.append(["W18X50", 7.50, 190.5, 0.570, 14.478])
    ws.append(["W18X35", 6.00, 152.4, 0.425, 10.795])
    wb.save(workbook_path)
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    manifest = {
        "catalog_id": "aisc_shapes_database",
        "catalog_version": "16.0",
        "publisher": "American Institute of Steel Construction",
        "official_landing_page": "https://www.aisc.org/aisc/publications/steel-construction-manual/shapes-database-v160/",
        "source_status": "ACQUIRED_FROM_OFFICIAL_AISC",
        "license_status": "AUTHORIZED_FOR_INTERNAL_USE",
        "worksheet_mapping_status": "APPROVED",
        "file_name": workbook_path.name,
        "file_size_bytes": workbook_path.stat().st_size,
        "sha256": digest,
    }
    mapping = {
        "worksheet": "Database v16.0",
        "header_row": 1,
        "designation_header": "AISC_Manual_Label",
        "properties": {
            "bf": {"us": "bf (in)", "metric": "bf (mm)"},
            "tf": {"us": "tf (in)", "metric": "tf (mm)"},
        },
    }
    manifest_path = tmp_path / "manifest.json"
    mapping_path = tmp_path / "mapping.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
    return workbook_path, manifest_path, mapping_path, manifest


def test_extracts_exact_row_and_preserves_both_published_unit_values(tmp_path):
    workbook, manifest_path, mapping_path, _ = _fixture(tmp_path)
    result = extract_mapped_shape_record(
        workbook, manifest_path=manifest_path, mapping_path=mapping_path,
        designation="W18X50",
    )
    assert result["designation"] == "W18X50"
    assert result["source_row"] == 2
    assert result["properties"]["bf"] == {"us": 7.5, "metric": 190.5}
    assert result["properties"]["tf"] == {"us": 0.57, "metric": 14.478}
    assert result["extraction_status"] == "EXTRACTED_PENDING_INDEPENDENT_SPOT_CHECK"
    assert result["engineering_status"] == "NOT_ESTABLISHED"


@pytest.mark.parametrize(
    ("field", "bad_value", "error"),
    [
        ("source_status", "OFFICIAL_SOURCE_IDENTIFIED_ACQUISITION_PENDING", "OFFICIAL_SOURCE_ACQUISITION_NOT_CONFIRMED"),
        ("license_status", "NOT_YET_REVIEWED_FOR_REPOSITORY_DISTRIBUTION", "CATALOG_LICENSE_NOT_AUTHORIZED_FOR_INTERNAL_USE"),
        ("worksheet_mapping_status", "NOT_STARTED", "CATALOG_WORKSHEET_MAPPING_NOT_APPROVED"),
    ],
)
def test_source_license_and_mapping_gates_fail_closed(tmp_path, field, bad_value, error):
    workbook, manifest_path, mapping_path, manifest = _fixture(tmp_path)
    manifest[field] = bad_value
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CatalogExtractionError, match=error):
        extract_mapped_shape_record(
            workbook, manifest_path=manifest_path, mapping_path=mapping_path,
            designation="W18X50",
        )


def test_workbook_hash_mismatch_fails_closed(tmp_path):
    workbook, manifest_path, mapping_path, manifest = _fixture(tmp_path)
    manifest["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CatalogExtractionError, match="CATALOG_SHA256_MISMATCH"):
        extract_mapped_shape_record(
            workbook, manifest_path=manifest_path, mapping_path=mapping_path,
            designation="W18X50",
        )


def test_duplicate_designation_fails_closed(tmp_path):
    workbook, manifest_path, mapping_path, manifest = _fixture(tmp_path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Database v16.0"
    ws.append(["AISC_Manual_Label", "bf (in)", "bf (mm)", "tf (in)", "tf (mm)"])
    ws.append(["W18X50", 7.5, 190.5, 0.57, 14.478])
    ws.append(["W18X50", 7.5, 190.5, 0.57, 14.478])
    wb.save(workbook)
    manifest["file_size_bytes"] = workbook.stat().st_size
    manifest["sha256"] = hashlib.sha256(workbook.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CatalogExtractionError, match="CATALOG_DESIGNATION_MATCH_COUNT_NOT_ONE"):
        extract_mapped_shape_record(
            workbook, manifest_path=manifest_path, mapping_path=mapping_path,
            designation="W18X50",
        )


def test_unmapped_or_missing_header_fails_closed(tmp_path):
    workbook, manifest_path, mapping_path, _ = _fixture(tmp_path)
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    mapping["properties"]["bf"]["metric"] = "guessed metric header"
    mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
    with pytest.raises(CatalogExtractionError, match="CATALOG_MAPPED_HEADER_NOT_FOUND"):
        extract_mapped_shape_record(
            workbook, manifest_path=manifest_path, mapping_path=mapping_path,
            designation="W18X50",
        )
