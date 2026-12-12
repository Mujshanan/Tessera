"""Project lifecycle service backed by Tessera's immutable revision store."""
from __future__ import annotations

from functools import wraps
from threading import RLock
from typing import TypeVar

from pydantic import BaseModel

from .project_records import ProjectRecord, RecordBase, StructuralElementRecord
from .versioning import ProjectVersionStore

RecordT = TypeVar("RecordT", bound=RecordBase)


def _serialized(method):
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class ProjectLifecycleService:
    """Append-only project records committed as immutable project revisions."""

    def __init__(self, store: ProjectVersionStore):
        self.store = store
        self._lock = RLock()

    @_serialized
    def create_project(self, project: ProjectRecord) -> str:
        if project.id != project.project_id:
            raise ValueError("Project record id must equal project_id")
        try:
            self.store.branch_head(project.id)
        except KeyError:
            pass
        else:
            raise ValueError(f"Project already exists: {project.id}")
        snapshot = {
            "schema": "TESSERA-PROJECT-1.0",
            "project": project.model_dump(mode="json"),
            "objects": {},
        }
        return self.store.create_project(
            project.id, snapshot, schema_version="1.0",
            author=project.created_by, message="Create project",
        )

    @_serialized
    def project_snapshot(self, project_id: str, revision_id: str | None = None) -> dict:
        if revision_id is None:
            revision_id = self.store.branch_head(project_id)["revision_id"]
        revision = self.store.get_revision(revision_id)
        if revision["project_id"] != project_id:
            raise ValueError("Revision belongs to another project")
        return revision["snapshot"]

    @_serialized
    def get_project(self, project_id: str) -> dict:
        head = self.store.branch_head(project_id)
        revision = self.store.get_revision(head["revision_id"])
        return {
            "project": revision["snapshot"]["project"],
            "revision_id": head["revision_id"],
            "snapshot_fingerprint": revision["snapshot_fingerprint"],
        }

    @_serialized
    def list_records(self, project_id: str, record_type: str | None = None) -> list[dict]:
        objects = self.project_snapshot(project_id).get("objects", {})
        records = list(objects.values())
        if record_type is not None:
            records = [record for record in records if record.get("record_type") == record_type]
        return sorted(records, key=lambda item: (item.get("created_at", ""), item["id"]))

    @_serialized
    def get_record(self, project_id: str, record_id: str) -> dict:
        objects = self.project_snapshot(project_id).get("objects", {})
        try:
            return objects[record_id]
        except KeyError as exc:
            raise KeyError(f"Unknown project record: {record_id}") from exc

    @_serialized
    def add_element(self, element: StructuralElementRecord) -> str:
        return self.add_record(element, record_type="structural_element")

    @_serialized
    def add_record(self, record: RecordT, *, record_type: str | None = None) -> str:
        if not isinstance(record, BaseModel):
            raise TypeError("record must be a validated Pydantic model")
        kind = record_type or type(record).__name__.removesuffix("Record").lower()
        head = self.store.branch_head(record.project_id)
        revision = self.store.get_revision(head["revision_id"])
        snapshot = revision["snapshot"]
        objects = dict(snapshot.get("objects", {}))
        if record.id in objects:
            raise ValueError(f"Record already exists: {record.id}")
        self._validate_relationships(record, objects)
        payload = record.model_dump(mode="json")
        payload["record_type"] = kind
        objects[record.id] = payload
        updated = {**snapshot, "objects": objects}
        return self.store.commit_snapshot(
            record.project_id, updated,
            expected_head_revision_id=head["revision_id"],
            schema_version="1.0", author=record.created_by,
            message=f"Add {kind} {record.id}",
        )

    @staticmethod
    def _validate_relationships(record: RecordBase, objects: dict) -> None:
        def require_record(record_id: str, expected_type: str, label: str) -> dict:
            found = objects.get(record_id)
            if found is None or found.get("record_type") != expected_type:
                raise ValueError(f"Unknown {label}: {record_id}")
            return found

        element_id = getattr(record, "element_id", None)
        if element_id is not None:
            require_record(element_id, "structural_element", "structural element")
        for related_id in getattr(record, "related_element_ids", ()):
            require_record(related_id, "structural_element", "structural element")
        for related_id in getattr(record, "related_document_revision_ids", ()):
            require_record(related_id, "document_revision", "document revision")
        drawing_id = getattr(record, "drawing_revision_id", None)
        if drawing_id is not None:
            drawing = require_record(drawing_id, "document_revision", "drawing revision")
            if drawing.get("document_type") != "drawing":
                raise ValueError("Inspection must reference a drawing revision")
        inspection_id = getattr(record, "inspection_id", None)
        if inspection_id is not None:
            require_record(inspection_id, "inspection", "inspection")
        observation_id = getattr(record, "observation_id", None)
        if observation_id is not None:
            require_record(observation_id, "site_observation", "site observation")
        supersedes_id = getattr(record, "supersedes_revision_id", None)
        if supersedes_id is not None:
            require_record(supersedes_id, "document_revision", "superseded document revision")
        subject_id = getattr(record, "subject_id", None)
        if subject_id is not None and subject_id not in objects:
            raise ValueError(f"Unknown engineering decision subject: {subject_id}")
        subject_revision_id = getattr(record, "subject_revision_id", None)
        if subject_revision_id is not None and subject_revision_id not in objects:
            raise ValueError(f"Unknown subject revision record: {subject_revision_id}")
        for affected_id in getattr(record, "affected_record_ids", ()):
            if affected_id not in objects:
                raise ValueError(f"Unknown affected record: {affected_id}")
