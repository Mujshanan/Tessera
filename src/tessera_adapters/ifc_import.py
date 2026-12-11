"""Read-only IFC import adapter producing staging records.

The adapter never mutates the project PEG or commits a project revision.
IfcOpenShell is optional; parsing untrusted IFC files must run in a
resource-constrained worker in deployed environments.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import (
    BaseModel, ConfigDict, Field, field_serializer, field_validator,
    model_validator,
)

from tessera_core.engineering_objects import (
    ModelSnapshot, Representation, _thaw_json_value,
    _validate_and_freeze_json,
)


ADAPTER_VERSION = "0.1.0"
MAX_IFC_FILE_BYTES = 256 * 1024 * 1024


class IfcImportError(RuntimeError):
    """Raised when an IFC file cannot be safely imported."""


class ImportedIfcObject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    representation: Representation
    object_type: str = Field(min_length=1)
    name: str | None = None
    description: str | None = None
    tag: str | None = None
    predefined_type: str | None = None
    spatial_container_global_id: str | None = None
    property_sets: Mapping[str, Any] = Field(default_factory=dict)

    @field_validator("property_sets", mode="before")
    @classmethod
    def property_sets_are_frozen_json(cls, value: Any) -> Any:
        return _validate_and_freeze_json(value)

    @field_serializer("property_sets")
    def serialize_property_sets(self, value: Mapping[str, Any]) -> Any:
        return _thaw_json_value(value)


class IfcImportBatch(BaseModel):
    """Frozen staging output. It is not a project revision or canonical commit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot: ModelSnapshot
    objects: tuple[ImportedIfcObject, ...]
    warnings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def native_ids_must_be_unique(self) -> "IfcImportBatch":
        ids = [item.representation.native_object_id for item in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate IFC GlobalId in import batch")
        if any(item.representation.source_snapshot_id != self.snapshot.id for item in self.objects):
            raise ValueError("all representations must reference the batch snapshot")
        return self


def _file_digest(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_ifc_file(
    path: str | Path,
    *,
    project_id: str,
    model_id: str,
    base_revision_id: str,
    imported_by: str,
    source_application: str | None = None,
    parent_snapshot_id: str | None = None,
    adapter_version: str = ADAPTER_VERSION,
) -> IfcImportBatch:
    """Parse an IFC STEP file into frozen staging records.

    No EngineeringObject or RepresentationLink is created automatically:
    identity reconciliation is a separate, policy-controlled operation.
    """
    source = Path(path)
    if source.suffix.lower() != ".ifc":
        raise IfcImportError("IFC_STEP_FILE_REQUIRED")
    if not source.is_file():
        raise IfcImportError("IFC_SOURCE_NOT_FOUND")
    size = source.stat().st_size
    if size <= 0:
        raise IfcImportError("IFC_SOURCE_EMPTY")
    if size > MAX_IFC_FILE_BYTES:
        raise IfcImportError("IFC_SOURCE_EXCEEDS_SIZE_LIMIT")

    try:
        import ifcopenshell
        import ifcopenshell.util.element
    except ImportError as exc:
        raise IfcImportError(
            "IfcOpenShell is required; install tessera-engineering[ifc]"
        ) from exc

    try:
        model = ifcopenshell.open(str(source))
    except Exception as exc:
        raise IfcImportError("IFC_PARSE_FAILED") from exc

    snapshot_id = str(uuid4())
    snapshot = ModelSnapshot(
        id=snapshot_id,
        project_id=project_id,
        application="IFC",
        model_id=model_id,
        source_filename=source.name,
        source_file_sha256=_file_digest(source),
        source_schema=str(getattr(model, "schema", "UNKNOWN")),
        source_application=source_application,
        adapter_version=adapter_version,
        imported_at=datetime.now(timezone.utc),
        imported_by=imported_by,
        parent_snapshot_id=parent_snapshot_id,
        base_revision_id=base_revision_id,
    )

    elements = list(model.by_type("IfcElement"))
    elements.sort(key=lambda element: (
        getattr(element, "GlobalId", None) or "", element.is_a()
    ))
    seen: set[str] = set()
    imported: list[ImportedIfcObject] = []
    warnings: list[str] = []

    for element in elements:
        global_id = getattr(element, "GlobalId", None)
        if not global_id:
            warnings.append(f"ELEMENT_WITHOUT_GLOBAL_ID_SKIPPED:{element.is_a()}")
            continue
        if global_id in seen:
            raise IfcImportError(f"DUPLICATE_GLOBAL_ID:{global_id}")
        seen.add(global_id)

        representation_id = str(uuid5(
            NAMESPACE_URL, f"tessera:ifc:{snapshot_id}:{global_id}"
        ))
        container = ifcopenshell.util.element.get_container(element)
        container_global_id = getattr(container, "GlobalId", None) if container else None

        try:
            property_sets = ifcopenshell.util.element.get_psets(
                element, should_inherit=True
            )
        except Exception:
            property_sets = {}
            warnings.append(f"PROPERTY_SET_EXTRACTION_FAILED:{global_id}")

        predefined = getattr(element, "PredefinedType", None)
        imported.append(ImportedIfcObject(
            representation=Representation(
                id=representation_id,
                project_id=project_id,
                application="IFC",
                model_id=model_id,
                native_object_id=global_id,
                native_object_type=element.is_a(),
                source_snapshot_id=snapshot_id,
                external_parent_id=container_global_id,
                external_name=getattr(element, "Name", None),
                first_seen_revision_id=base_revision_id,
            ),
            object_type=element.is_a(),
            name=getattr(element, "Name", None),
            description=getattr(element, "Description", None),
            tag=getattr(element, "Tag", None),
            predefined_type=(
                str(predefined) if predefined not in (None, "NOTDEFINED") else None
            ),
            spatial_container_global_id=container_global_id,
            property_sets=property_sets,
        ))

    return IfcImportBatch(
        snapshot=snapshot,
        objects=tuple(imported),
        warnings=tuple(warnings),
    )
