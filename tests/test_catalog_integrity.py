import hashlib

import pytest

from tessera_core.catalog_integrity import (
    CatalogIntegrityError,
    build_source_record,
    canonical_record_sha256,
    sha256_file,
    verify_catalog_file,
)


def sample_file(tmp_path):
    path = tmp_path / "aisc-shapes-database-v16.0.xlsx"
    path.write_bytes(b"test-workbook-bytes-for-integrity-only")
    return path


def test_sha256_file_hashes_exact_bytes_in_chunks(tmp_path):
    path = sample_file(tmp_path)
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    assert sha256_file(path, chunk_size=5) == expected


def test_catalog_hash_match_reports_byte_identity_not_engineering_certification(tmp_path):
    path = sample_file(tmp_path)
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    result = verify_catalog_file(path, expected)
    assert result["hash_status"] == "MATCH"
    assert result["engineering_status"] == "NOT_ESTABLISHED"


def test_catalog_hash_mismatch_fails_closed(tmp_path):
    path = sample_file(tmp_path)
    with pytest.raises(CatalogIntegrityError, match="CATALOG_SHA256_MISMATCH"):
        verify_catalog_file(path, "0" * 64)


@pytest.mark.parametrize("bad_hash", ["", "not-a-hash", "A" * 64, "a" * 63])
def test_invalid_expected_hash_is_rejected(tmp_path, bad_hash):
    path = sample_file(tmp_path)
    with pytest.raises(CatalogIntegrityError, match="EXPECTED_SHA256"):
        verify_catalog_file(path, bad_hash)


def test_missing_catalog_file_is_rejected(tmp_path):
    with pytest.raises(CatalogIntegrityError, match="CATALOG_FILE_NOT_FOUND"):
        sha256_file(tmp_path / "missing.xlsx")


def test_invalid_chunk_size_is_rejected(tmp_path):
    path = sample_file(tmp_path)
    with pytest.raises(CatalogIntegrityError, match="CHUNK_SIZE_MUST_BE_POSITIVE"):
        sha256_file(path, chunk_size=0)


def test_source_record_starts_pending_and_hashes_deterministically(tmp_path):
    path = sample_file(tmp_path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    record = build_source_record(
        path=path,
        expected_sha256=digest,
        source_title="AISC Shapes Database v16.0",
        publisher="American Institute of Steel Construction",
        edition="v16.0",
        source_url="https://www.aisc.org/",
        retrieved_on="2026-12-13",
    )
    assert record.authorization_status == "PENDING"
    assert record.extraction_status == "NOT_STARTED"
    assert record.file_sha256 == digest
    assert canonical_record_sha256(record) == canonical_record_sha256(record)


def test_source_record_rejects_invalid_date(tmp_path):
    path = sample_file(tmp_path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(CatalogIntegrityError, match="RETRIEVED_ON_MUST_BE_ISO_DATE"):
        build_source_record(
            path=path,
            expected_sha256=digest,
            source_title="AISC Shapes Database v16.0",
            publisher="AISC",
            edition="v16.0",
            source_url="https://www.aisc.org/",
            retrieved_on="13/12/2026",
        )


def test_source_record_requires_metadata(tmp_path):
    path = sample_file(tmp_path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(CatalogIntegrityError, match="PUBLISHER_REQUIRED"):
        build_source_record(
            path=path,
            expected_sha256=digest,
            source_title="AISC Shapes Database v16.0",
            publisher=" ",
            edition="v16.0",
            source_url="https://www.aisc.org/",
            retrieved_on="2026-12-13",
        )
