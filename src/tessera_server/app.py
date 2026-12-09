"""FastAPI application serving the Tessera workplace API and optional built UI."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tessera_server.service import WorkplaceService


class StructureUpdate(BaseModel):
    span_m: float | None = Field(default=None, gt=0)
    rise_m: float | None = Field(default=None, gt=0)
    area_m2: float | None = Field(default=None, gt=0)
    elastic_modulus_pa: float | None = Field(default=None, gt=0)
    steel_density_kg_m3: float | None = Field(default=None, gt=0)


class RunWorkspaceRequest(BaseModel):
    structure: StructureUpdate | None = None
    load_N: float | None = Field(default=None, gt=0)
    custom_enabled: bool | None = None
    custom_code: str | None = None
    message: str = "Interactive workspace run"


def create_app(database_path: str | None = None) -> FastAPI:
    """Create a FastAPI app bound to a WorkplaceService."""
    db_path = database_path or os.environ.get("TESSERA_DB_PATH", ".tessera/workplace.sqlite")
    service = WorkplaceService(db_path)

    app = FastAPI(title="Tessera Structural Workplace API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.workplace = service

    @app.get("/api/health")
    def health():
        return {"status": "ok", "project_id": service.project_id}

    @app.get("/api/workspace")
    def get_workspace():
        return service.get_workspace_state()

    @app.post("/api/workspace/run")
    def run_workspace(req: RunWorkspaceRequest):
        try:
            structure_dict = (
                req.structure.model_dump(exclude_none=True)
                if req.structure is not None else None
            )
            return service.run_update(
                structure=structure_dict,
                load_N=req.load_N,
                custom_enabled=req.custom_enabled,
                custom_code=req.custom_code,
                message=req.message,
            )
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/nodes/{node_id}/source")
    def get_node_source(node_id: str):
        try:
            return service.get_node_source(node_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/nodes/MODEL/fork")
    def fork_model_node():
        return service.fork_model_node()

    @app.post("/api/nodes/MODEL/reset")
    def reset_model_node():
        return service.reset_model_node()

    @app.get("/api/revisions")
    def list_revisions():
        return {"revisions": service.list_revisions()}

    @app.get("/api/revisions/{revision_id}/diff")
    def diff_revision(revision_id: str):
        try:
            return service.diff_revision(revision_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    ui_dist = Path(__file__).resolve().parents[2] / "ui" / "dist"
    if ui_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(ui_dist), html=True), name="ui")

    return app


app = create_app()
