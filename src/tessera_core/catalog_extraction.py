"""Fail-closed extraction of explicitly mapped AISC Shapes Database rows.

This module deliberately does not discover or guess workbook columns. A reviewer
must create an explicit mapping from the official workbook's Readme/headers,
and the manifest must separately record acquisition, license authorization and
mapping approval. Extracted values retain their original US and metric values;
no unit conversion or design approval is inferred here.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Any

from .catalog_integrity import CatalogIntegrityError, sha256_file


class CatalogExtractionError(CatalogIntegrityError):
    """Raised when source, mapping, or row extraction gates are not satisfied."""


def _read_json(path: str | Path, error_code: str) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogExtractionError(error_code) from exc
    if not isinstance(value, dict):
        raise CatalogExtractionError(error_code)
    return value


def _canonical_sha256(value: dict[str, Any]) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _numeric_cell(value: Any, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CatalogExtractionError(f"PROPERTY_NOT_NUMERIC:{key}")
    number = float(value)
    if not math.isfinite(number):
        raise CatalogExtractionError(f"PROPERTY_NOT_FINITE:{key}")
    return number


def extract_mapped_shape_record(
    workbook_path: str | Path,
    *,
    manifest_path: str | Path,
    mapping_path: str | Path,
    designation: str,
) -> dict[str, Any]:
    """Extract one row only after all acquisition and mapping gates are explicit.

    Required manifest states:
      source_status == ACQUIRED_FROM_OFFICIAL_AISC
      license_status == AUTHORIZED_FOR_INTERNAL_USE
      worksheet_mapping_status == APPROVED

    The mapping file must identify exact worksheet/header labels and both
    customary and metric columns for each property. It is an auditable
    human-reviewed mapping, not an inferred header matcher.
    """
    manifest = _read_json(manifest_path, "CATALOG_MANIFEST_INVALID")
    mapping = _read_json(mapping_path, "CATALOG_COLUMN_MAPPING_INVALID")
    workbook = Path(workbook_path)
    if not isinstance(designation, str) or not designation.strip():
        raise CatalogExtractionError("CATALOG_DESIGNATION_REQUIRED")

    if manifest.get("catalog_id") != "aisc_shapes_database" or manifest.get("catalog_version") != "16.0":
        raise CatalogExtractionError("CATALOG_ID_OR_VERSION_MISMATCH")
    if manifest.get("publisher") != "American Institute of Steel Construction":
        raise CatalogExtractionError("CATALOG_PUBLISHER_MISMATCH")
    official_url = manifest.get("official_landing_page")
    if not isinstance(official_url, str) or not official_url.startswith("https://www.aisc.org/"):
        raise CatalogExtractionError("CATALOG_OFFICIAL_SOURCE_URL_INVALID")
    if manifest.get("source_status") != "ACQUIRED_FROM_OFFICIAL_AISC":
        raise CatalogExtractionError("OFFICIAL_SOURCE_ACQUISITION_NOT_CONFIRMED")
    if manifest.get("license_status") != "AUTHORIZED_FOR_INTERNAL_USE":
        raise CatalogExtractionError("CATALOG_LICENSE_NOT_AUTHORIZED_FOR_INTERNAL_USE")
    if manifest.get("worksheet_mapping_status") != "APPROVED":
        raise CatalogExtractionError("CATALOG_WORKSHEET_MAPPING_NOT_APPROVED")
    if not workbook.is_file():
        raise CatalogExtractionError("CATALOG_FILE_NOT_FOUND")
    if manifest.get("file_name") != workbook.name:
        raise CatalogExtractionError("CATALOG_FILENAME_MISMATCH")
    if manifest.get("file_size_bytes") != workbook.stat().st_size:
        raise CatalogExtractionError("CATALOG_FILE_SIZE_MISMATCH")
    expected_hash = manifest.get("sha256")
    if not isinstance(expected_hash, str) or len(expected_hash) != 64:
        raise CatalogExtractionError("CATALOG_MANIFEST_SHA256_INVALID")
    actual_hash = sha256_file(workbook)
    if actual_hash != expected_hash:
        raise CatalogExtractionError("CATALOG_SHA256_MISMATCH")

    required_mapping = ("worksheet", "header_row", "designation_header", "properties")
    if any(key not in mapping for key in required_mapping):
        raise CatalogExtractionError("CATALOG_MAPPING_FIELDS_MISSING")
    if not isinstance(mapping["worksheet"], str) or not mapping["worksheet"].strip():
        raise CatalogExtractionError("CATALOG_MAPPING_WORKSHEET_INVALID")
    if not isinstance(mapping["header_row"], int) or mapping["header_row"] < 1:
        raise CatalogExtractionError("CATALOG_MAPPING_HEADER_ROW_INVALID")
    if not isinstance(mapping["designation_header"], str) or not mapping["designation_header"].strip():
        raise CatalogExtractionError("CATALOG_MAPPING_DESIGNATION_HEADER_INVALID")
    properties = mapping["properties"]
    if not isinstance(properties, dict) or not properties:
        raise CatalogExtractionError("CATALOG_MAPPING_PROPERTIES_INVALID")
    for key, columns in properties.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(columns, dict):
            raise CatalogExtractionError("CATALOG_MAPPING_PROPERTY_INVALID")
        if not all(isinstance(columns.get(unit), str) and columns[unit].strip() for unit in ("us", "metric")):
            raise CatalogExtractionError(f"CATALOG_MAPPING_BOTH_UNIT_COLUMNS_REQUIRED:{key}")

    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise CatalogExtractionError("OPENPYXL_REQUIRED_FOR_XLSX_EXTRACTION") from exc

    try:
        book = load_workbook(workbook, read_only=True, data_only=True)
    except Exception as exc:
        raise CatalogExtractionError("CATALOG_WORKBOOK_UNREADABLE") from exc
    try:
        sheet_name = mapping["worksheet"]
        if sheet_name not in book.sheetnames:
            raise CatalogExtractionError("CATALOG_WORKSHEET_NOT_FOUND")
        sheet = book[sheet_name]
        header_values = next(
            sheet.iter_rows(
                min_row=mapping["header_row"], max_row=mapping["header_row"],
                values_only=True,
            ),
            (),
        )
        headers = [str(value).strip() if value is not None else "" for value in header_values]
        if len(headers) != len(set(h for h in headers if h)):
            raise CatalogExtractionError("CATALOG_DUPLICATE_HEADER_LABELS")
        header_index = {header: index for index, header in enumerate(headers) if header}
        required_headers = {mapping["designation_header"]}
        for columns in properties.values():
            required_headers.update((columns["us"], columns["metric"]))
        missing = sorted(required_headers - set(header_index))
        if missing:
            raise CatalogExtractionError("CATALOG_MAPPED_HEADER_NOT_FOUND:" + ",".join(missing))

        designation_index = header_index[mapping["designation_header"]]
        matches: list[tuple[int, tuple[Any, ...]]] = []
        for row_number, row in enumerate(
            sheet.iter_rows(min_row=mapping["header_row"] + 1, values_only=True),
            start=mapping["header_row"] + 1,
        ):
            if designation_index < len(row) and row[designation_index] is not None:
                if str(row[designation_index]).strip().upper() == designation.strip().upper():
                    matches.append((row_number, row))
        if len(matches) != 1:
            raise CatalogExtractionError(
                "CATALOG_DESIGNATION_MATCH_COUNT_NOT_ONE:" + str(len(matches))
            )
        source_row, row = matches[0]
        extracted: dict[str, dict[str, float]] = {}
        for key, columns in properties.items():
            us_value = row[header_index[columns["us"]]] if header_index[columns["us"]] < len(row) else None
            metric_value = row[header_index[columns["metric"]]] if header_index[columns["metric"]] < len(row) else None
            extracted[key] = {
                "us": _numeric_cell(us_value, key + ".us"),
                "metric": _numeric_cell(metric_value, key + ".metric"),
            }
        mapping_hash = _canonical_sha256(mapping)
        return {
            "schema": "TESSERA-AISC-SHAPE-EXTRACT-0.1",
            "catalog_id": "aisc_shapes_database",
            "catalog_version": "16.0",
            "designation": designation.strip().upper(),
            "publisher": manifest.get("publisher"),
            "source_url": manifest.get("official_landing_page"),
            "workbook_filename": workbook.name,
            "workbook_sha256": actual_hash,
            "workbook_size_bytes": workbook.stat().st_size,
            "worksheet": sheet_name,
            "source_row": source_row,
            "mapping_sha256": mapping_hash,
            "properties": extracted,
            "extraction_status": "EXTRACTED_PENDING_INDEPENDENT_SPOT_CHECK",
            "engineering_status": "NOT_ESTABLISHED",
        }
    finally:
        book.close()
