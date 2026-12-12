from fastapi.testclient import TestClient

from tessera_api import create_app
from tessera_core.project_service import ProjectLifecycleService
from tessera_core.versioning import ProjectVersionStore


def make_client():
    store = ProjectVersionStore()
    service = ProjectLifecycleService(store)
    app = create_app(
        service,
        authorize=lambda principal, method, path: principal == "engineer-1",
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


def test_design_to_site_records_share_identity_and_immutable_revisions():
    client, store = make_client()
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

    inspection = {
        "id": "INS-COL-017-001",
        "project_id": "PRJ-001",
        "created_by": "site-engineer-1",
        "element_id": "COL-L02-017",
        "drawing_revision_id": "DWG-S-017-R01",
        "inspection_type": "reinforcement",
        "status": "submitted",
        "measurements": {"cover_mm": 40},
        "evidence_ids": ["EV-PHOTO-001"],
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
        "COL-L02-017", "DWG-S-017-R01", "INS-COL-017-001"
    }
    assert len({element_revision, drawing_revision, inspection_revision}) == 3

    original = store.get_revision(initial_revision)["snapshot"]
    assert original["objects"] == {}
    history = store.history("PRJ-001")
    assert len(history) == 4


def test_inspection_rejects_unknown_element_or_non_drawing_revision():
    client, _ = make_client()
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


def test_api_requires_authenticated_authorized_principal():
    client, _ = make_client()
    missing = client.get("/api/v1/projects/PRJ-001")
    assert missing.status_code == 401

    denied = client.get(
        "/api/v1/projects/PRJ-001",
        headers={"X-Tessera-Principal": "untrusted-user"},
    )
    assert denied.status_code == 403


def test_path_project_must_match_record_project():
    client, _ = make_client()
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


def test_duplicate_record_identity_is_rejected_without_mutating_history():
    client, store = make_client()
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
    try:
        element.attributes["section"]["width_mm"] = 500
        assert False, "nested attributes must be immutable"
    except TypeError:
        pass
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
    try:
        inspection.measurements["cover"]["measured_mm"] = 40
        assert False, "nested measurements must be immutable"
    except TypeError:
        pass
    assert inspection.model_dump(mode="json")["measurements"] == {
        "cover": {"measured_mm": 35}
    }
