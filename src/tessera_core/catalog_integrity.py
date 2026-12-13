"""Byte-level integrity utilities for controlled AISC section-catalog acquisition.

A matching SHA-256 establishes byte identity only. It does not establish
publisher authenticity, licensing permission, extraction correctness, or
engineering suitability.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class CatalogIntegrityError(ValueError):
    """Raised when catalog bytes or their declared identity are invalid."""


@dataclass(frozen=True)
class CatalogSourceRecord:
    source_title: str
    publisher: str
    edition: str
    source_url: str
    retrieved_on: str
    filename: str
    file_sha256: str
    file_size_bytes: int
    authorization_status: str = "PENDING"
    extraction_status: str = "NOT_STARTED"


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Hash exact file bytes without loading the workbook into memory."""
    file_path = Path(path)
    if not file_path.is_file():
        raise CatalogIntegrityError("CATALOG_FILE_NOT_FOUND")
    if chunk_size <= 0:
        raise CatalogIntegrityError("CHUNK_SIZE_MUST_BE_POSITIVE")
    digest = sha256()
    with file_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_catalog_file(path: str | Path, expected_sha256: str) -> dict[str, object]:
    """Verify byte identity against a separately approved expected digest."""
    if not isinstance(expected_sha256, str) or not _SHA256_RE.fullmatch(expected_sha256):
        raise CatalogIntegrityError("EXPECTED_SHA256_MUST_BE_LOWERCASE_SHA256")
    file_path = Path(path)
    actual = sha256_file(file_path)
    if actual != expected_sha256:
        raise CatalogIntegrityError("CATALOG_SHA256_MISMATCH")
    return {
        "filename": file_path.name,
        "file_size_bytes": file_path.stat().st_size,
        "sha256": actual,
        "hash_status": "MATCH",
        "engineering_status": "NOT_ESTABLISHED",
    }


def build_source_record(
    *,
    path: str | Path,
    expected_sha256: str,
    source_title: str,
    publisher: str,
    edition: str,
    source_url: str,
    retrieved_on: str,
) -> CatalogSourceRecord:
    """Create a provenance record after byte verification; no trust is inferred."""
    verified = verify_catalog_file(path, expected_sha256)
    for name, value in (
        ("source_title", source_title),
        ("publisher", publisher),
        ("edition", edition),
        ("source_url", source_url),
    ):
        if not isinstance(value, str) or not value.strip():
            raise CatalogIntegrityError(f"{name.upper()}_REQUIRED")
    try:
        date.fromisoformat(retrieved_on)
    except (TypeError, ValueError) as exc:
        raise CatalogIntegrityError("RETRIEVED_ON_MUST_BE_ISO_DATE") from exc
    return CatalogSourceRecord(
        source_title=source_title.strip(),
        publisher=publisher.strip(),
        edition=edition.strip(),
        source_url=source_url.strip(),
        retrieved_on=retrieved_on,
        filename=str(verified["filename"]),
        file_sha256=str(verified["sha256"]),
        file_size_bytes=int(verified["file_size_bytes"]),
    )


def canonical_record_sha256(record: CatalogSourceRecord) -> str:
    payload = asdict(record)
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
