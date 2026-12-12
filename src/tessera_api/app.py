"""FastAPI transport for the versioned Tessera project lifecycle service.

Authentication is supplied by the deployment boundary. The injected authorizer
must derive principals from a trusted identity provider, not trust arbitrary
client-supplied headers on an internet-exposed deployment.
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status

from tessera_core.project_records import (
    CalculationRevisionRecord, ChangeRecord, DocumentRevisionRecord,
    EngineeringDecisionRecord, InspectionRecord, NCRRecord, ProjectRecord,
    RFIRecord, SiteObservationRecord, StructuralElementRecord,
)
from tessera_core.project_service import ProjectLifecycleService
from tessera_core.versioning import ConcurrentUpdateError

Authorizer = Callable[[str, str, str], bool]


def create_app(
    service: ProjectLifecycleService,
    *,
    authorize: Authorizer,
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

    @app.post("/api/v1/projects/{project_id}/engineering-decisions", status_code=status.HTTP_201_CREATED)
    def create_engineering_decision(project_id: str, record: EngineeringDecisionRecord):
        return add(project_id, record, "engineering_decision")

    @app.post("/api/v1/projects/{project_id}/changes", status_code=status.HTTP_201_CREATED)
    def create_change(project_id: str, record: ChangeRecord):
        return add(project_id, record, "change")

    return app
