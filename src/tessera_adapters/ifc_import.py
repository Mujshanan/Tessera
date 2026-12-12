"""Read-only IFC import adapter producing staging records.

The adapter never mutates the project PEG or commits a project revision.
IfcOpenShell is optional; parsing untrusted IFC files must run in a
resource-constrained worker in deployed environments.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import (
    BaseModel, ConfigDict, Field, field_serializer, field_validator,
    model_validator,
)

from tessera_core.engineering_objects import (
    ModelSnapshot, Representation, _thaw_json_value,
    _validate_and_freeze_json,
)


ADAPTER_VERSION = "0.2.0"
MAX_IFC_FILE_BYTES = 256 * 1024 * 1024


class IfcImportError(RuntimeError):
    """Raised when an IFC file cannot be safely imported."""


class ExtractionException(BaseModel):
    """A source entity or property extraction condition that must remain visible."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1)
    entity_type: str = Field(min_length=1)
    source_entity_id: str | None = None
    severity: Literal["INFO", "WARNING", "BLOCKING"]
    message: str = Field(min_length=1)


class ExtractionSummary(BaseModel):
    """Accounting for every IfcElement candidate examined by the adapter."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_count: int = Field(ge=0)
    extracted_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)
    blocking_exception_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    inventory_complete: bool

    @model_validator(mode="after")
    def counts_must_reconcile(self) -> "ExtractionSummary":
        if self.candidate_count != self.extracted_count + self.excluded_count:
            raise ValueError("candidate count must equal extracted plus excluded")
        return self


class ImportedIfcObject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    representation: Representation
    object_type: str = Field(min_length=1)
    name: str | None = None
    description: str | None = None
    tag: str | None = None
    predefined_type: str | None = None
    spatial_container_global_id: str | None = None
    property_sets: Any = Field(default_factory=dict)
    property_extraction_status: Literal[
        "SUCCEEDED_WITH_PROPERTIES", "SUCCEEDED_EMPTY", "PARTIAL", "FAILED"
    ] = "SUCCEEDED_EMPTY"

    @field_validator("property_sets", mode="before")
    @classmethod
    def property_sets_are_frozen_json(cls, value: Any) -> Any:
        return _validate_and_freeze_json(value)

    @field_serializer("property_sets")
    def serialize_property_sets(self, value: Any) -> Any:
        return _thaw_json_value(value)


class IfcImportBatch(BaseModel):
    """Frozen staging output. It is not a project revision or canonical commit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot: ModelSnapshot
    objects: tuple[ImportedIfcObject, ...]
    exceptions: tuple[ExtractionException, ...] = ()
    summary: ExtractionSummary
    # Retained for compatibility with the first M4.1 prototype. New consumers
    # should use structured exceptions rather than parse warning strings.
    warnings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def native_ids_must_be_unique(self) -> "IfcImportBatch":
        ids = [item.representation.native_object_id for item in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate IFC GlobalId in import batch")
        if any(item.representation.source_snapshot_id != self.snapshot.id for item in self.objects):
            raise ValueError("all representations must reference the batch snapshot")
        if self.summary.extracted_count != len(self.objects):
            raise ValueError("summary extracted_count must match staging objects")
        if self.summary.blocking_exception_count != sum(
            item.severity == "BLOCKING" for item in self.exceptions
        ):
            raise ValueError("summary blocking exception count is inconsistent")
        if self.summary.warning_count != sum(
            item.severity == "WARNING" for item in self.exceptions
        ):
            raise ValueError("summary warning count is inconsistent")
        return self

    @property
    def inventory_accepted(self) -> bool:
        """Whether staging has no blocking extraction conditions."""
        return self.summary.inventory_complete and self.summary.blocking_exception_count == 0


def _source_bytes(path: Path) -> bytes:
    """Read once into an immutable byte string, enforcing the limit during read."""
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_IFC_FILE_BYTES + 1)
    except OSError as exc:
        raise IfcImportError("IFC_SOURCE_READ_FAILED") from exc
    if not data:
        raise IfcImportError("IFC_SOURCE_EMPTY")
    if len(data) > MAX_IFC_FILE_BYTES:
        raise IfcImportError("IFC_SOURCE_EXCEEDS_SIZE_LIMIT")
    return data


def _step_entity_id(element: Any) -> str | None:
    try:
        instance_id = element.id()
    except Exception:
        return None
    return f"#{instance_id}" if instance_id else None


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
    """Parse staged IFC STEP bytes into frozen records with explicit accounting.

    The source is read once. SHA-256 is computed over those exact bytes and
    IfcOpenShell parses a temporary artifact containing the same bytes. No
    EngineeringObject or RepresentationLink is created automatically.
    """
    source = Path(path)
    if source.suffix.lower() != ".ifc":
        raise IfcImportError("IFC_STEP_FILE_REQUIRED")
    if not source.is_file():
        raise IfcImportError("IFC_SOURCE_NOT_FOUND")

    source_bytes = _source_bytes(source)
    source_hash = sha256(source_bytes).hexdigest()

    try:
        import ifcopenshell
        import ifcopenshell.util.element
    except ImportError as exc:
        raise IfcImportError(
            "IfcOpenShell is required; install tessera-engineering[ifc]"
        ) from exc

    try:
        # Parse the exact bytes hashed above, not the mutable original path.
        with TemporaryDirectory(prefix="tessera-ifc-") as staging_dir:
            staged_path = Path(staging_dir) / source.name
            staged_path.write_bytes(source_bytes)
            model = ifcopenshell.open(str(staged_path))
    except Exception as exc:
        raise IfcImportError("IFC_PARSE_FAILED") from exc

    snapshot_id = str(uuid4())
    snapshot = ModelSnapshot(
        id=snapshot_id,
        project_id=project_id,
        application="IFC",
        model_id=model_id,
        source_filename=source.name,
        source_file_sha256=source_hash,
        source_schema=str(getattr(model, "schema", "UNKNOWN")),
        source_application=source_application,
        adapter_version=adapter_version,
        imported_at=datetime.now(timezone.utc),
        imported_by=imported_by,
        parent_snapshot_id=parent_snapshot_id,
        base_revision_id=base_revision_id,
    )

    try:
        elements = list(model.by_type("IfcElement"))
    except Exception as exc:
        raise IfcImportError("IFC_ELEMENT_ENUMERATION_FAILED") from exc
    elements.sort(key=lambda element: (
        getattr(element, "GlobalId", None) or "",
        element.is_a(),
        _step_entity_id(element) or "",
    ))

    # Do not choose an arbitrary winner when duplicate native identities exist.
    ids_by_element: list[str | None] = [
        getattr(element, "GlobalId", None) or None for element in elements
    ]
    id_counts: dict[str, int] = {}
    for global_id in ids_by_element:
        if global_id:
            id_counts[global_id] = id_counts.get(global_id, 0) + 1

    imported: list[ImportedIfcObject] = []
    exceptions: list[ExtractionException] = []
    excluded_count = 0

    for element, global_id in zip(elements, ids_by_element):
        entity_type = element.is_a()
        step_id = _step_entity_id(element)

        if not global_id:
            excluded_count += 1
            exceptions.append(ExtractionException(
                code="MISSING_GLOBAL_ID",
                entity_type=entity_type,
                source_entity_id=step_id,
                severity="BLOCKING",
                message="IfcElement has no usable GlobalId; no representation was created.",
            ))
            continue

        if id_counts[global_id] > 1:
            excluded_count += 1
            exceptions.append(ExtractionException(
                code="DUPLICATE_GLOBAL_ID",
                entity_type=entity_type,
                source_entity_id=step_id,
                severity="BLOCKING",
                message=f"GlobalId {global_id!r} occurs more than once; all occurrences were excluded.",
            ))
            continue

        representation_id = str(uuid5(
            NAMESPACE_URL, f"tessera:ifc:{snapshot_id}:{global_id}"
        ))
        try:
            container = ifcopenshell.util.element.get_container(element)
            container_global_id = getattr(container, "GlobalId", None) if container else None
        except Exception as exc:
            container_global_id = None
            exceptions.append(ExtractionException(
                code="SPATIAL_CONTAINER_EXTRACTION_FAILED",
                entity_type=entity_type,
                source_entity_id=step_id,
                severity="WARNING",
                message=f"Spatial-container extraction failed: {type(exc).__name__}.",
            ))

        try:
            property_sets = ifcopenshell.util.element.get_psets(
                element, should_inherit=True
            )
            property_status = (
                "SUCCEEDED_WITH_PROPERTIES" if property_sets else "SUCCEEDED_EMPTY"
            )
        except Exception as exc:
            property_sets = {}
            property_status = "FAILED"
            exceptions.append(ExtractionException(
                code="PROPERTY_SET_EXTRACTION_FAILED",
                entity_type=entity_type,
                source_entity_id=step_id,
                severity="BLOCKING",
                message=f"Property-set extraction failed: {type(exc).__name__}.",
            ))

        predefined = getattr(element, "PredefinedType", None)
        imported.append(ImportedIfcObject(
            representation=Representation(
                id=representation_id,
                project_id=project_id,
                application="IFC",
                model_id=model_id,
                native_object_id=global_id,
                native_object_type=entity_type,
                source_snapshot_id=snapshot_id,
                external_parent_id=container_global_id,
                external_name=getattr(element, "Name", None),
                observed_against_revision_id=base_revision_id,
            ),
            object_type=entity_type,
            name=getattr(element, "Name", None),
            description=getattr(element, "Description", None),
            tag=getattr(element, "Tag", None),
            predefined_type=(
                str(predefined) if predefined not in (None, "NOTDEFINED") else None
            ),
            spatial_container_global_id=container_global_id,
            property_sets=property_sets,
            property_extraction_status=property_status,
        ))

    blocking_count = sum(item.severity == "BLOCKING" for item in exceptions)
    warning_count = sum(item.severity == "WARNING" for item in exceptions)
    summary = ExtractionSummary(
        candidate_count=len(elements),
        extracted_count=len(imported),
        excluded_count=excluded_count,
        blocking_exception_count=blocking_count,
        warning_count=warning_count,
        inventory_complete=(len(elements) == len(imported) + excluded_count),
    )
    return IfcImportBatch(
        snapshot=snapshot,
        objects=tuple(imported),
        exceptions=tuple(exceptions),
        summary=summary,
        warnings=tuple(item.code for item in exceptions),
    )
