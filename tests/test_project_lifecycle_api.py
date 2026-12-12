import pytest
from fastapi.testclient import TestClient

from tessera_api import create_app
from tessera_core.project_service import ProjectLifecycleService
from tessera_core.evidence_store import EvidenceBlobStore
from tessera_core.versioning import ProjectVersionStore


def make_client(tmp_path):
    store = ProjectVersionStore()
    evidence_store = EvidenceBlobStore(tmp_path / "evidence", max_bytes=1024)
    service = ProjectLifecycleService(store, evidence_store)
    app = create_app(
        service,
        authorize=lambda principal, method, path: principal in {"engineer-1", "checker-1", "agent-1"},
        authorize_capability=lambda principal, capability: (
            (principal == "engineer-1" and capability == "review.assign")
            or (principal == "checker-1" and capability == "review.decide.engineering_approval")
        ),
    )
    return TestClient(app), store


def headers():
    return {"X-Tessera-Principal": "engineer-1"}


def create_project(client):
    response = client.post(
        "/api/v1/projects",
        headers=headers(),
        json={
            "id": "PRJ-001",
            "project_id": "PRJ-001",
            "created_by": "engineer-1",
            "name": "RC Demonstration Building",
            "site_location": "Test site",
        },
    )
    assert response.status_code == 201
    return response.json()["revision_id"]


def test_design_to_site_records_share_identity_and_immutable_revisions(tmp_path):
    client, store = make_client(tmp_path)
    initial_revision = create_project(client)

    element = {
        "id": "COL-L02-017",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "reference": "COL-L02-017",
        "element_type": "reinforced_concrete_column",
        "level": "L02",
        "grid_reference": "B-4",
        "attributes": {"width_mm": 400, "depth_mm": 400},
    }
    response = client.post(
        "/api/v1/projects/PRJ-001/elements", headers=headers(), json=element
    )
    assert response.status_code == 201
    element_revision = response.json()["revision_id"]
    assert element_revision != initial_revision

    drawing = {
        "id": "DWG-S-017-R01",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "document_id": "DWG-S-017",
        "revision": "R01",
        "document_type": "drawing",
        "title": "Column reinforcement detail",
        "sha256": "a" * 64,
        "status": "released",
        "related_element_ids": ["COL-L02-017"],
    }
    response = client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=drawing,
    )
    assert response.status_code == 201
    drawing_revision = response.json()["revision_id"]

    evidence_response = client.post(
        "/api/v1/projects/PRJ-001/evidence?related_record_ids=COL-L02-017",
        headers={**headers(), "X-Filename": "pre-pour-photo.jpg", "Content-Type": "image/jpeg"},
        content=b"site-photo-bytes",
    )
    assert evidence_response.status_code == 201
    evidence_id = evidence_response.json()["evidence"]["id"]

    inspection = {
        "id": "INS-COL-017-001",
        "project_id": "PRJ-001",
        "created_by": "site-engineer-1",
        "element_id": "COL-L02-017",
        "drawing_revision_id": "DWG-S-017-R01",
        "inspection_type": "reinforcement",
        "status": "submitted",
        "measurements": {"cover_mm": 40},
        "evidence_ids": [evidence_id],
    }
    response = client.post(
        "/api/v1/projects/PRJ-001/inspections",
        headers=headers(), json=inspection,
    )
    assert response.status_code == 201
    inspection_revision = response.json()["revision_id"]

    records = client.get(
        "/api/v1/projects/PRJ-001/records", headers=headers()
    ).json()["records"]
    assert {record["id"] for record in records} == {
        "COL-L02-017", "DWG-S-017-R01", "INS-COL-017-001", evidence_id
    }
    assert len({element_revision, drawing_revision, inspection_revision}) == 3

    original = store.get_revision(initial_revision)["snapshot"]
    assert original["objects"] == {}
    history = store.history("PRJ-001")
    assert len(history) == 5


def test_inspection_rejects_unknown_element_or_non_drawing_revision(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    payload = {
        "id": "INS-001",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "element_id": "MISSING",
        "drawing_revision_id": "MISSING-DWG",
        "inspection_type": "reinforcement",
    }
    response = client.post(
        "/api/v1/projects/PRJ-001/inspections",
        headers=headers(), json=payload,
    )
    assert response.status_code == 409
    assert "structural element" in response.json()["detail"]


def test_api_requires_authenticated_authorized_principal(tmp_path):
    client, _ = make_client(tmp_path)
    missing = client.get("/api/v1/projects/PRJ-001")
    assert missing.status_code == 401

    denied = client.get(
        "/api/v1/projects/PRJ-001",
        headers={"X-Tessera-Principal": "untrusted-user"},
    )
    assert denied.status_code == 403


def test_path_project_must_match_record_project(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    payload = {
        "id": "COL-001",
        "project_id": "OTHER-PROJECT",
        "created_by": "engineer-1",
        "reference": "COL-001",
        "element_type": "reinforced_concrete_column",
    }
    response = client.post(
        "/api/v1/projects/PRJ-001/elements",
        headers=headers(), json=payload,
    )
    assert response.status_code == 422


def test_duplicate_record_identity_is_rejected_without_mutating_history(tmp_path):
    client, store = make_client(tmp_path)
    create_project(client)
    payload = {
        "id": "COL-001",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "reference": "COL-001",
        "element_type": "reinforced_concrete_column",
    }
    first = client.post(
        "/api/v1/projects/PRJ-001/elements", headers=headers(), json=payload
    )
    assert first.status_code == 201
    before = len(store.history("PRJ-001"))
    duplicate = client.post(
        "/api/v1/projects/PRJ-001/elements", headers=headers(), json=payload
    )
    assert duplicate.status_code == 409
    assert len(store.history("PRJ-001")) == before


def test_lifecycle_json_fields_are_deeply_immutable_and_json_serializable():
    from tessera_core.project_records import StructuralElementRecord, InspectionRecord

    element = StructuralElementRecord(
        id="COL-IMMUTABLE",
        project_id="PRJ-IMMUTABLE",
        created_by="engineer-1",
        reference="COL-IMMUTABLE",
        element_type="reinforced_concrete_column",
        attributes={"section": {"width_mm": 400}},
    )
    with pytest.raises(TypeError):
        element.attributes["section"]["width_mm"] = 500
    assert element.model_dump(mode="json")["attributes"] == {
        "section": {"width_mm": 400}
    }

    inspection = InspectionRecord(
        id="INS-IMMUTABLE",
        project_id="PRJ-IMMUTABLE",
        created_by="site-engineer",
        element_id="COL-IMMUTABLE",
        drawing_revision_id="DWG-R01",
        inspection_type="reinforcement",
        measurements={"cover": {"measured_mm": 35}},
    )
    with pytest.raises(TypeError):
        inspection.measurements["cover"]["measured_mm"] = 40
    assert inspection.model_dump(mode="json")["measurements"] == {
        "cover": {"measured_mm": 35}
    }


def test_evidence_upload_download_is_hash_bound_and_project_scoped(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    payload = b"reinforcement inspection image payload"
    uploaded = client.post(
        "/api/v1/projects/PRJ-001/evidence",
        headers={**headers(), "X-Filename": "../cover-photo.jpg", "Content-Type": "image/jpeg"},
        content=payload,
    )
    assert uploaded.status_code == 201
    evidence = uploaded.json()["evidence"]
    assert evidence["file_name"] == "cover-photo.jpg"
    assert evidence["byte_size"] == len(payload)
    assert len(evidence["sha256"]) == 64

    downloaded = client.get(
        f"/api/v1/projects/PRJ-001/evidence/{evidence['id']}",
        headers=headers(),
    )
    assert downloaded.status_code == 200
    assert downloaded.content == payload
    assert downloaded.headers["x-content-sha256"] == evidence["sha256"]
    assert downloaded.headers["etag"] == f'"{evidence["sha256"]}"'

    wrong_project = client.get(
        f"/api/v1/projects/OTHER/evidence/{evidence['id']}",
        headers=headers(),
    )
    assert wrong_project.status_code == 404


def test_evidence_upload_rejects_oversize_and_missing_filename(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    too_large = client.post(
        "/api/v1/projects/PRJ-001/evidence",
        headers={**headers(), "X-Filename": "large.bin"},
        content=b"x" * 1025,
    )
    assert too_large.status_code == 413

    no_name = client.post(
        "/api/v1/projects/PRJ-001/evidence",
        headers=headers(),
        content=b"bytes",
    )
    assert no_name.status_code == 422


def test_evidence_blob_store_detects_tampering_and_rejects_bad_digest(tmp_path):
    from tessera_core.evidence_store import EvidenceBlobStore, EvidenceIntegrityError

    store = EvidenceBlobStore(tmp_path / "tamper")
    digest, _ = store.put(b"original evidence")
    path = tmp_path / "tamper" / digest[:2] / digest
    path.write_bytes(b"tampered evidence")
    with pytest.raises(EvidenceIntegrityError):
        store.get(digest)
    with pytest.raises(ValueError):
        store.get("../not-a-digest")


def test_document_revision_digest_must_match_uploaded_evidence(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    payload = b"issued drawing revision bytes"
    uploaded = client.post(
        "/api/v1/projects/PRJ-001/evidence",
        headers={**headers(), "X-Filename": "S-017-R02.pdf", "Content-Type": "application/pdf"},
        content=payload,
    )
    assert uploaded.status_code == 201
    evidence = uploaded.json()["evidence"]

    document = {
        "id": "DWG-S-017-R02",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "document_id": "DWG-S-017",
        "revision": "R02",
        "document_type": "drawing",
        "title": "Column reinforcement detail R02",
        "sha256": "0" * 64,
        "status": "in_review",
        "evidence_id": evidence["id"],
    }
    mismatch = client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=document,
    )
    assert mismatch.status_code == 409
    assert "does not match" in mismatch.json()["detail"]

    document["sha256"] = evidence["sha256"]
    accepted = client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=document,
    )
    assert accepted.status_code == 201


def test_repeated_evidence_upload_is_idempotent(tmp_path):
    client, store = make_client(tmp_path)
    create_project(client)
    payload = b"same inspection photo"
    headers_with_file = {
        **headers(), "X-Filename": "photo.jpg", "Content-Type": "image/jpeg"
    }
    first = client.post(
        "/api/v1/projects/PRJ-001/evidence",
        headers=headers_with_file, content=payload,
    )
    before = len(store.history("PRJ-001"))
    second = client.post(
        "/api/v1/projects/PRJ-001/evidence",
        headers=headers_with_file, content=payload,
    )
    assert first.status_code == second.status_code == 201
    assert first.json()["evidence"]["id"] == second.json()["evidence"]["id"]
    assert len(store.history("PRJ-001")) == before


def test_dependency_impact_traversal_and_cycle_rejection(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    element = {
        "id": "COL-DEP-001",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "reference": "COL-DEP-001",
        "element_type": "reinforced_concrete_column",
    }
    assert client.post(
        "/api/v1/projects/PRJ-001/elements",
        headers=headers(), json=element,
    ).status_code == 201

    calculation = {
        "id": "CALC-COL-DEP-001-R01",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "calculation_id": "CALC-COL-DEP-001",
        "revision": "R01",
        "calculation_type": "BS8110_RC_COLUMN",
        "input_fingerprint": "1" * 64,
        "output_fingerprint": "2" * 64,
        "related_element_ids": ["COL-DEP-001"],
    }
    assert client.post(
        "/api/v1/projects/PRJ-001/calculation-revisions",
        headers=headers(), json=calculation,
    ).status_code == 201

    drawing = {
        "id": "DWG-COL-DEP-001-R01",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "document_id": "DWG-COL-DEP-001",
        "revision": "R01",
        "document_type": "drawing",
        "title": "Column detail",
        "sha256": "a" * 64,
        "status": "draft",
        "related_element_ids": ["COL-DEP-001"],
    }
    assert client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=drawing,
    ).status_code == 201

    edges = [
        {
            "id": "DEP-COL-CALC",
            "project_id": "PRJ-001",
            "created_by": "engineer-1",
            "upstream_record_id": "COL-DEP-001",
            "downstream_record_id": "CALC-COL-DEP-001-R01",
            "dependency_type": "derived_from",
            "rationale": "Calculation uses the column geometry and design inputs",
        },
        {
            "id": "DEP-CALC-DWG",
            "project_id": "PRJ-001",
            "created_by": "engineer-1",
            "upstream_record_id": "CALC-COL-DEP-001-R01",
            "downstream_record_id": "DWG-COL-DEP-001-R01",
            "dependency_type": "derived_from",
            "rationale": "Drawing detail is based on the approved calculation output",
        },
    ]
    for edge in edges:
        response = client.post(
            "/api/v1/projects/PRJ-001/dependencies",
            headers=headers(), json=edge,
        )
        assert response.status_code == 201, response.text

    impact = client.get(
        "/api/v1/projects/PRJ-001/dependencies/impact/COL-DEP-001",
        headers=headers(),
    )
    assert impact.status_code == 200
    result = impact.json()
    assert result["impact_count"] == 2
    assert [item["record_id"] for item in result["impacted_records"]] == [
        "CALC-COL-DEP-001-R01", "DWG-COL-DEP-001-R01"
    ]
    assert result["impacted_records"][1]["depth"] == 2
    assert result["impacted_records"][1]["requires_reassessment"] is True

    cycle = {
        "id": "DEP-DWG-COL-CYCLE",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "upstream_record_id": "DWG-COL-DEP-001-R01",
        "downstream_record_id": "COL-DEP-001",
        "dependency_type": "references",
        "rationale": "This edge would create a cycle",
    }
    rejected = client.post(
        "/api/v1/projects/PRJ-001/dependencies",
        headers=headers(), json=cycle,
    )
    assert rejected.status_code == 409
    assert "cycle" in rejected.json()["detail"]



def test_review_decision_is_human_capability_gated_and_fingerprint_bound(tmp_path):
    client, store = make_client(tmp_path)
    create_project(client)
    element = {
        "id": "COL-REVIEW-001",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "reference": "COL-REVIEW-001",
        "element_type": "reinforced_concrete_column",
    }
    created = client.post(
        "/api/v1/projects/PRJ-001/elements", headers=headers(), json=element
    )
    assert created.status_code == 201

    fingerprint = client.get(
        "/api/v1/projects/PRJ-001/records/COL-REVIEW-001/fingerprint",
        headers=headers(),
    ).json()["fingerprint"]
    assignment = {
        "id": "REV-ASSIGN-001",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "subject_record_id": "COL-REVIEW-001",
        "subject_fingerprint": fingerprint,
        "assigned_reviewer": "checker-1",
        "review_scope": "engineering_approval",
    }
    assigned = client.post(
        "/api/v1/projects/PRJ-001/review-assignments",
        headers=headers(), json=assignment,
    )
    assert assigned.status_code == 201, assigned.text

    decision = {
        "id": "REV-DECISION-001",
        "project_id": "PRJ-001",
        "created_by": "checker-1",
        "assignment_id": "REV-ASSIGN-001",
        "subject_record_id": "COL-REVIEW-001",
        "subject_fingerprint": fingerprint,
        "outcome": "accepted",
        "rationale": "Independent engineering check completed against this exact revision.",
    }
    agent_attempt = client.post(
        "/api/v1/projects/PRJ-001/review-decisions",
        headers={"X-Tessera-Principal": "agent-1"}, json={**decision, "created_by": "agent-1"},
    )
    assert agent_attempt.status_code == 403

    reviewer_headers = {"X-Tessera-Principal": "checker-1"}
    accepted = client.post(
        "/api/v1/projects/PRJ-001/review-decisions",
        headers=reviewer_headers, json=decision,
    )
    assert accepted.status_code == 201, accepted.text

    duplicate = client.post(
        "/api/v1/projects/PRJ-001/review-decisions",
        headers=reviewer_headers, json={**decision, "id": "REV-DECISION-002"},
    )
    assert duplicate.status_code == 409

    history = store.history("PRJ-001")
    assert any("review_assignment" in item.get("message", "") for item in history)
    assert any("review_decision" in item.get("message", "") for item in history)


def test_review_assignment_rejects_self_review_and_wrong_fingerprint(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    element = {
        "id": "COL-REVIEW-002",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "reference": "COL-REVIEW-002",
        "element_type": "reinforced_concrete_column",
    }
    assert client.post(
        "/api/v1/projects/PRJ-001/elements", headers=headers(), json=element
    ).status_code == 201
    fingerprint = client.get(
        "/api/v1/projects/PRJ-001/records/COL-REVIEW-002/fingerprint",
        headers=headers(),
    ).json()["fingerprint"]
    base = {
        "id": "REV-ASSIGN-002",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "subject_record_id": "COL-REVIEW-002",
        "subject_fingerprint": fingerprint,
        "assigned_reviewer": "checker-1",
        "review_scope": "engineering_check",
    }
    wrong_hash = client.post(
        "/api/v1/projects/PRJ-001/review-assignments",
        headers=headers(), json={**base, "subject_fingerprint": "0" * 64},
    )
    assert wrong_hash.status_code == 409
    self_review = client.post(
        "/api/v1/projects/PRJ-001/review-assignments",
        headers=headers(), json={**base, "assigned_reviewer": "engineer-1"},
    )
    assert self_review.status_code == 409


def test_review_decision_is_rejected_after_document_revision_is_superseded(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)

    first_revision = {
        "id": "DWG-REV-STALE-R01",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "document_id": "DWG-REV-STALE",
        "revision": "R01",
        "document_type": "drawing",
        "title": "Column reinforcement detail",
        "sha256": "1" * 64,
        "status": "in_review",
    }
    created = client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=first_revision,
    )
    assert created.status_code == 201, created.text

    fingerprint = client.get(
        "/api/v1/projects/PRJ-001/records/DWG-REV-STALE-R01/fingerprint",
        headers=headers(),
    ).json()["fingerprint"]
    assignment = {
        "id": "REV-STALE-ASSIGN",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "subject_record_id": "DWG-REV-STALE-R01",
        "subject_fingerprint": fingerprint,
        "assigned_reviewer": "checker-1",
        "review_scope": "engineering_approval",
    }
    assigned = client.post(
        "/api/v1/projects/PRJ-001/review-assignments",
        headers=headers(), json=assignment,
    )
    assert assigned.status_code == 201, assigned.text

    second_revision = {
        **first_revision,
        "id": "DWG-REV-STALE-R02",
        "revision": "R02",
        "supersedes_revision_id": "DWG-REV-STALE-R01",
        "sha256": "2" * 64,
    }
    superseded = client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=second_revision,
    )
    assert superseded.status_code == 201, superseded.text

    decision = {
        "id": "REV-STALE-DECISION",
        "project_id": "PRJ-001",
        "created_by": "checker-1",
        "assignment_id": "REV-STALE-ASSIGN",
        "subject_record_id": "DWG-REV-STALE-R01",
        "subject_fingerprint": fingerprint,
        "outcome": "accepted",
        "rationale": "Attempted approval of a superseded drawing revision.",
    }
    rejected = client.post(
        "/api/v1/projects/PRJ-001/review-decisions",
        headers={"X-Tessera-Principal": "checker-1"},
        json=decision,
    )
    assert rejected.status_code == 409
    assert "superseded" in rejected.json()["detail"]


def test_superseding_revision_must_share_logical_document_identity(tmp_path):
    client, _ = make_client(tmp_path)
    create_project(client)
    original = {
        "id": "DWG-IDENTITY-R01",
        "project_id": "PRJ-001",
        "created_by": "engineer-1",
        "document_id": "DWG-IDENTITY",
        "revision": "R01",
        "document_type": "drawing",
        "title": "Original detail",
        "sha256": "1" * 64,
        "status": "in_review",
    }
    assert client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=original,
    ).status_code == 201
    unrelated = {
        **original,
        "id": "DWG-OTHER-R02",
        "document_id": "DWG-OTHER",
        "revision": "R02",
        "supersedes_revision_id": "DWG-IDENTITY-R01",
        "sha256": "2" * 64,
    }
    response = client.post(
        "/api/v1/projects/PRJ-001/document-revisions",
        headers=headers(), json=unrelated,
    )
    assert response.status_code == 409
    assert "same logical record" in response.json()["detail"]
