"""FastAPI transport for the versioned Tessera project lifecycle service.

Authentication is supplied by the deployment boundary. The injected authorizer
must derive principals from a trusted identity provider, not trust arbitrary
client-supplied headers on an internet-exposed deployment.
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status

from tessera_core.project_records import (
    CalculationRevisionRecord, ChangeRecord, DocumentRevisionRecord,
    EngineeringDecisionRecord, InspectionRecord, NCRRecord, ProjectRecord, RecordDependencyRecord,
    RFIRecord, SiteObservationRecord, StructuralElementRecord,
    ReviewAssignmentRecord, ReviewDecisionRecord,
)
from tessera_core.project_service import ProjectLifecycleService
from tessera_core.versioning import ConcurrentUpdateError

Authorizer = Callable[[str, str, str], bool]
CapabilityAuthorizer = Callable[[str, str], bool]


def create_app(
    service: ProjectLifecycleService,
    *,
    authorize: Authorizer,
    authorize_capability: CapabilityAuthorizer | None = None,
) -> FastAPI:
    """Create the API with a mandatory host-provided authorization policy.

    The authorizer receives (principal, HTTP method, URL path). It must return
    True only after authenticating the principal and authorizing that operation.
    """

    def authorize_request(
        request: Request,
        principal: str | None = Header(default=None, alias="X-Tessera-Principal"),
    ) -> None:
        if not principal:
            raise HTTPException(status_code=401, detail="Authenticated principal required")
        if not authorize(principal, request.method, request.url.path):
            raise HTTPException(status_code=403, detail="Operation not authorized")

    def require_capability(principal: str, capability: str) -> None:
        # Fail closed unless the host supplies a trusted identity/role policy.
        if authorize_capability is None or not authorize_capability(principal, capability):
            raise HTTPException(status_code=403, detail=f"Capability required: {capability}")

    app = FastAPI(
        title="Tessera Project Lifecycle API",
        version="0.1.0",
        dependencies=[Depends(authorize_request)],
        description=(
            "Versioned structural project records. This API does not grant "
            "engineering approval or convert CAL verification into approval."
        ),
    )

    def add(project_id: str, record, record_type: str):
        if record.project_id != project_id:
            raise HTTPException(status_code=422, detail="project_id does not match path")
        try:
            revision_id = service.add_record(record, record_type=record_type)
            return {
                "record": record.model_dump(mode="json"),
                "revision_id": revision_id,
            }
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ConcurrentUpdateError as exc:
            raise HTTPException(status_code=409, detail="Concurrent project update") from exc

    @app.post("/api/v1/projects", status_code=status.HTTP_201_CREATED)
    def create_project(project: ProjectRecord):
        if project.id != project.project_id:
            raise HTTPException(status_code=422, detail="id must equal project_id")
        try:
            revision_id = service.create_project(project)
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"project": project.model_dump(mode="json"), "revision_id": revision_id}

    @app.get("/api/v1/projects/{project_id}")
    def get_project(project_id: str):
        try:
            return service.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/projects/{project_id}/records")
    def list_records(project_id: str, record_type: str | None = None):
        try:
            return {"records": service.list_records(project_id, record_type)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/projects/{project_id}/records/{record_id}")
    def get_record(project_id: str, record_id: str):
        try:
            return service.get_record(project_id, record_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/projects/{project_id}/evidence", status_code=status.HTTP_201_CREATED)
    async def upload_evidence(
        project_id: str,
        request: Request,
        related_record_ids: list[str] = Query(default=[]),
    ):
        principal = request.headers.get("X-Tessera-Principal", "")
        file_name = request.headers.get("X-Filename", "")
        media_type = request.headers.get("Content-Type", "application/octet-stream")
        if not file_name:
            raise HTTPException(status_code=422, detail="X-Filename header is required")
        if service.evidence_store is None:
            raise HTTPException(status_code=503, detail="Evidence storage is not configured")
        chunks = []
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > service.evidence_store.max_bytes:
                raise HTTPException(status_code=413, detail="Evidence exceeds upload size limit")
            chunks.append(chunk)
        if total == 0:
            raise HTTPException(status_code=422, detail="Evidence body must not be empty")
        try:
            record, revision_id = service.add_evidence(
                project_id=project_id,
                file_name=file_name,
                media_type=media_type,
                content=b"".join(chunks),
                created_by=principal,
                related_record_ids=tuple(related_record_ids),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"evidence": record.model_dump(mode="json"), "revision_id": revision_id}

    @app.get("/api/v1/projects/{project_id}/evidence/{evidence_id}")
    def download_evidence(project_id: str, evidence_id: str):
        try:
            record, content = service.get_evidence(project_id, evidence_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        from urllib.parse import quote
        disposition = f"attachment; filename*=UTF-8''{quote(record.file_name)}"
        return Response(
            content=content,
            media_type=record.media_type,
            headers={
                "Content-Disposition": disposition,
                "ETag": f'"{record.sha256}"',
                "X-Content-SHA256": record.sha256,
            },
        )

    @app.post("/api/v1/projects/{project_id}/elements", status_code=status.HTTP_201_CREATED)
    def create_element(project_id: str, element: StructuralElementRecord):
        return add(project_id, element, "structural_element")

    @app.post("/api/v1/projects/{project_id}/document-revisions", status_code=status.HTTP_201_CREATED)
    def create_document_revision(project_id: str, record: DocumentRevisionRecord):
        return add(project_id, record, "document_revision")

    @app.post("/api/v1/projects/{project_id}/calculation-revisions", status_code=status.HTTP_201_CREATED)
    def create_calculation_revision(project_id: str, record: CalculationRevisionRecord):
        return add(project_id, record, "calculation_revision")

    @app.post("/api/v1/projects/{project_id}/inspections", status_code=status.HTTP_201_CREATED)
    def create_inspection(project_id: str, record: InspectionRecord):
        return add(project_id, record, "inspection")

    @app.post("/api/v1/projects/{project_id}/observations", status_code=status.HTTP_201_CREATED)
    def create_observation(project_id: str, record: SiteObservationRecord):
        return add(project_id, record, "site_observation")

    @app.post("/api/v1/projects/{project_id}/rfis", status_code=status.HTTP_201_CREATED)
    def create_rfi(project_id: str, record: RFIRecord):
        return add(project_id, record, "rfi")

    @app.post("/api/v1/projects/{project_id}/ncrs", status_code=status.HTTP_201_CREATED)
    def create_ncr(project_id: str, record: NCRRecord):
        return add(project_id, record, "ncr")

    @app.post("/api/v1/projects/{project_id}/dependencies", status_code=status.HTTP_201_CREATED)
    def create_dependency(project_id: str, record: RecordDependencyRecord):
        return add(project_id, record, "record_dependency")

    @app.get("/api/v1/projects/{project_id}/dependencies/impact/{record_id}")
    def dependency_impact(project_id: str, record_id: str):
        try:
            return service.get_dependency_impact(project_id, record_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/projects/{project_id}/engineering-decisions", status_code=status.HTTP_201_CREATED)
    def create_engineering_decision(project_id: str, record: EngineeringDecisionRecord, request: Request):
        principal = request.headers.get("X-Tessera-Principal", "")
        require_capability(principal, "engineering.decision")
        if record.approved_by != principal or record.created_by != principal:
            raise HTTPException(status_code=403, detail="Decision author must match authenticated principal")
        return add(project_id, record, "engineering_decision")


    @app.get("/api/v1/projects/{project_id}/records/{record_id}/fingerprint")
    def get_record_fingerprint(project_id: str, record_id: str):
        try:
            record = service.get_record(project_id, record_id)
            return {
                "record_id": record_id,
                "fingerprint": service.record_fingerprint(record),
                "project_revision_id": service.store.branch_head(project_id)["revision_id"],
            }
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/projects/{project_id}/review-assignments", status_code=status.HTTP_201_CREATED)
    def create_review_assignment(project_id: str, record: ReviewAssignmentRecord, request: Request):
        principal = request.headers.get("X-Tessera-Principal", "")
        require_capability(principal, "review.assign")
        if record.project_id != project_id or record.created_by != principal:
            raise HTTPException(status_code=422, detail="Assignment project/creator must match request context")
        try:
            revision_id = service.add_review_assignment(record)
            return {"record": record.model_dump(mode="json"), "revision_id": revision_id}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ConcurrentUpdateError as exc:
            raise HTTPException(status_code=409, detail="Concurrent project update") from exc

    @app.post("/api/v1/projects/{project_id}/review-decisions", status_code=status.HTTP_201_CREATED)
    def create_review_decision(project_id: str, record: ReviewDecisionRecord, request: Request):
        principal = request.headers.get("X-Tessera-Principal", "")
        if record.project_id != project_id or record.created_by != principal:
            raise HTTPException(status_code=422, detail="Decision project/creator must match request context")
        try:
            assignment = service.get_record(project_id, record.assignment_id)
            if assignment.get("record_type") != "review_assignment":
                raise KeyError(f"Unknown review assignment: {record.assignment_id}")
            scope = assignment.get("review_scope")
            require_capability(principal, f"review.decide.{scope}")
            revision_id = service.add_review_decision(record)
            return {"record": record.model_dump(mode="json"), "revision_id": revision_id}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ConcurrentUpdateError as exc:
            raise HTTPException(status_code=409, detail="Concurrent project update") from exc

    @app.post("/api/v1/projects/{project_id}/changes", status_code=status.HTTP_201_CREATED)
    def create_change(project_id: str, record: ChangeRecord):
        return add(project_id, record, "change")

    return app
