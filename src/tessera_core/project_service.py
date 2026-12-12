"""Project lifecycle service backed by Tessera's immutable revision store."""
from __future__ import annotations

from functools import wraps
import hashlib
import json
from threading import RLock
from typing import TypeVar

from pydantic import BaseModel

from .evidence_store import EvidenceBlobStore
from .project_records import (
    CalculationRevisionRecord, EvidenceRecord, ProjectRecord, RecordBase,
    RecordDependencyRecord, StructuralElementRecord, ReviewAssignmentRecord,
    ReviewDecisionRecord,
)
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

    def __init__(self, store: ProjectVersionStore, evidence_store: EvidenceBlobStore | None = None):
        self.store = store
        self.evidence_store = evidence_store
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
    def add_evidence(
        self, *, project_id: str, file_name: str, media_type: str,
        content: bytes, created_by: str, related_record_ids: tuple[str, ...] = (),
        evidence_id: str | None = None,
    ) -> tuple[EvidenceRecord, str]:
        if self.evidence_store is None:
            raise RuntimeError("Evidence blob storage is not configured")
        safe_name = file_name.replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not safe_name or safe_name in {".", ".."} or any(ord(ch) < 32 or ord(ch) == 127 for ch in safe_name):
            raise ValueError("Invalid evidence filename")
        if not self.store.branch_head(project_id):
            raise KeyError(project_id)
        objects = self.project_snapshot(project_id).get("objects", {})
        for related_id in related_record_ids:
            if related_id not in objects:
                raise ValueError(f"Unknown related record: {related_id}")
        digest, size = self.evidence_store.put(content)
        stable_id = evidence_id or f"EV-{digest[:24]}"
        if stable_id in objects and evidence_id is None:
            existing = EvidenceRecord.model_validate({
                key: value for key, value in objects[stable_id].items()
                if key != "record_type"
            })
            if existing.sha256 != digest:
                raise ValueError("Evidence ID collision")
            return existing, self.store.branch_head(project_id)["revision_id"]
        record = EvidenceRecord(
            id=stable_id,
            project_id=project_id,
            created_by=created_by,
            file_name=safe_name,
            media_type=media_type or "application/octet-stream",
            byte_size=size,
            sha256=digest,
            related_record_ids=related_record_ids,
        )
        revision_id = self.add_record(record, record_type="evidence")
        return record, revision_id

    @_serialized
    def get_dependency_impact(self, project_id: str, record_id: str) -> dict:
        objects = self.project_snapshot(project_id).get("objects", {})
        if record_id not in objects:
            raise KeyError(f"Unknown project record: {record_id}")
        adjacency: dict[str, list[dict]] = {}
        for item in objects.values():
            if item.get("record_type") != "record_dependency":
                continue
            adjacency.setdefault(item["upstream_record_id"], []).append(item)

        queue = [(record_id, 0, [record_id], [])]
        visited = {record_id}
        impacts = []
        while queue:
            current, depth, path, dependency_types = queue.pop(0)
            for edge in sorted(adjacency.get(current, []), key=lambda x: x["downstream_record_id"]):
                downstream = edge["downstream_record_id"]
                if downstream in visited:
                    continue
                visited.add(downstream)
                next_path = path + [downstream]
                next_types = dependency_types + [edge["dependency_type"]]
                impacts.append({
                    "record_id": downstream,
                    "record_type": objects[downstream]["record_type"],
                    "depth": depth + 1,
                    "dependency_path": next_path,
                    "dependency_types": next_types,
                    "requires_reassessment": True,
                    "status": "POTENTIALLY_AFFECTED",
                })
                queue.append((downstream, depth + 1, next_path, next_types))
        return {
            "source_record_id": record_id,
            "project_revision_id": self.store.branch_head(project_id)["revision_id"],
            "impacted_records": impacts,
            "impact_count": len(impacts),
            "interpretation": (
                "Potential dependency impact only. Recalculation, re-verification, "
                "and engineering disposition remain explicit workflow decisions."
            ),
        }

    @_serialized
    def get_evidence(self, project_id: str, evidence_id: str) -> tuple[EvidenceRecord, bytes]:
        if self.evidence_store is None:
            raise RuntimeError("Evidence blob storage is not configured")
        payload = self.get_record(project_id, evidence_id)
        if payload.get("record_type") != "evidence":
            raise KeyError(f"Unknown project evidence: {evidence_id}")
        record = EvidenceRecord.model_validate({
            key: value for key, value in payload.items() if key != "record_type"
        })
        content = self.evidence_store.get(record.sha256)
        if len(content) != record.byte_size:
            raise ValueError("Evidence byte size does not match metadata")
        return record, content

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
            expected_type = (
                "calculation_revision"
                if isinstance(record, CalculationRevisionRecord)
                else "document_revision"
            )
            superseded = require_record(
                supersedes_id, expected_type, "superseded revision"
            )
            logical_id_field = (
                "calculation_id"
                if expected_type == "calculation_revision"
                else "document_id"
            )
            if superseded.get(logical_id_field) != getattr(record, logical_id_field):
                raise ValueError("Superseded revision must belong to the same logical record")
        subject_id = getattr(record, "subject_id", None)
        if subject_id is not None and subject_id not in objects:
            raise ValueError(f"Unknown engineering decision subject: {subject_id}")
        subject_revision_id = getattr(record, "subject_revision_id", None)
        if subject_revision_id is not None and subject_revision_id not in objects:
            raise ValueError(f"Unknown subject revision record: {subject_revision_id}")
        for affected_id in getattr(record, "affected_record_ids", ()):
            if affected_id not in objects:
                raise ValueError(f"Unknown affected record: {affected_id}")
        for evidence_id in getattr(record, "evidence_ids", ()):
            require_record(evidence_id, "evidence", "evidence record")
        evidence_id = getattr(record, "evidence_id", None)
        if evidence_id is not None:
            evidence = require_record(evidence_id, "evidence", "evidence record")
            document_digest = getattr(record, "sha256", None)
            if document_digest is not None and evidence.get("sha256") != document_digest:
                raise ValueError("Document SHA-256 does not match attached evidence")
        for related_id in getattr(record, "related_record_ids", ()):
            if related_id not in objects:
                raise ValueError(f"Unknown related record: {related_id}")
        if isinstance(record, RecordDependencyRecord):
            upstream = record.upstream_record_id
            downstream = record.downstream_record_id
            if upstream == downstream:
                raise ValueError("A record cannot depend on itself")
            if upstream not in objects or downstream not in objects:
                raise ValueError("Dependency endpoints must exist in this project")
            adjacency: dict[str, list[str]] = {}
            for item in objects.values():
                if item.get("record_type") == "record_dependency":
                    adjacency.setdefault(item["upstream_record_id"], []).append(
                        item["downstream_record_id"]
                    )
                    if (
                        item["upstream_record_id"] == upstream
                        and item["downstream_record_id"] == downstream
                        and item["dependency_type"] == record.dependency_type
                    ):
                        raise ValueError("Duplicate record dependency")
            pending = [downstream]
            seen = set()
            while pending:
                node = pending.pop()
                if node == upstream:
                    raise ValueError("Dependency would create a cycle")
                if node in seen:
                    continue
                seen.add(node)
                pending.extend(adjacency.get(node, ()))


    @staticmethod
    def record_fingerprint(record_payload: dict) -> str:
        """Hash the complete immutable record payload, including its record type."""
        canonical = json.dumps(
            record_payload, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    @staticmethod
    def _assert_subject_not_superseded(subject_id: str, objects: dict) -> None:
        """Reject review of a revision with an explicit downstream supersession."""
        subject = objects.get(subject_id)
        if subject is None:
            raise KeyError(f"Unknown review subject: {subject_id}")
        subject_type = subject.get("record_type")
        if subject_type not in {"document_revision", "calculation_revision"}:
            return
        superseded_ids = {subject_id}
        changed = True
        while changed:
            changed = False
            for candidate_id, candidate in objects.items():
                if (
                    candidate.get("record_type") == subject_type
                    and candidate.get("supersedes_revision_id") in superseded_ids
                    and candidate_id not in superseded_ids
                ):
                    superseded_ids.add(candidate_id)
                    changed = True
        if len(superseded_ids) > 1:
            raise ValueError(
                "Review subject has been superseded; create an assignment for the current revision"
            )

    @_serialized
    def add_review_assignment(self, assignment: ReviewAssignmentRecord) -> str:
        objects = self.project_snapshot(assignment.project_id).get("objects", {})
        subject = objects.get(assignment.subject_record_id)
        if subject is None:
            raise KeyError(f"Unknown review subject: {assignment.subject_record_id}")
        self._assert_subject_not_superseded(assignment.subject_record_id, objects)
        actual = self.record_fingerprint(subject)
        if actual != assignment.subject_fingerprint:
            raise ValueError("Review assignment fingerprint does not match subject record")
        if assignment.assigned_reviewer == assignment.created_by:
            raise ValueError("Review assignment must be assigned to a different principal")
        return self.add_record(assignment, record_type="review_assignment")

    @_serialized
    def add_review_decision(self, decision: ReviewDecisionRecord) -> str:
        objects = self.project_snapshot(decision.project_id).get("objects", {})
        assignment_payload = objects.get(decision.assignment_id)
        if assignment_payload is None or assignment_payload.get("record_type") != "review_assignment":
            raise KeyError(f"Unknown review assignment: {decision.assignment_id}")
        assignment = ReviewAssignmentRecord.model_validate({
            key: value for key, value in assignment_payload.items() if key != "record_type"
        })
        if decision.created_by != assignment.assigned_reviewer:
            raise PermissionError("Only the assigned reviewer may submit this decision")
        if (
            decision.subject_record_id != assignment.subject_record_id
            or decision.subject_fingerprint != assignment.subject_fingerprint
        ):
            raise ValueError("Decision does not match the assigned subject fingerprint")
        subject = objects.get(assignment.subject_record_id)
        if subject is None or self.record_fingerprint(subject) != assignment.subject_fingerprint:
            raise ValueError("Assigned subject has changed; create a new review assignment")
        self._assert_subject_not_superseded(assignment.subject_record_id, objects)
        if any(
            item.get("record_type") == "review_decision"
            and item.get("assignment_id") == assignment.id
            for item in objects.values()
        ):
            raise ValueError("A decision already exists for this review assignment")
        return self.add_record(decision, record_type="review_decision")
