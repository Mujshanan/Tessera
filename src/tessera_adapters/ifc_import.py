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


ADAPTER_VERSION = "0.1.1"
MAX_IFC_FILE_BYTES = 256 * 1024 * 1024
ExtractionSeverity = Literal["INFO", "WARNING", "BLOCKING"]
PropertyExtractionStatus = Literal[
    "SUCCEEDED_WITH_PROPERTIES",
    "SUCCEEDED_EMPTY",
    "PARTIAL",
    "FAILED",
]


class IfcImportError(RuntimeError):
    """Raised when an IFC file cannot be safely imported."""


class ExtractionException(BaseModel):
    """A source entity that could not be represented without loss or ambiguity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1)
    entity_type: str = Field(min_length=1)
    source_entity_id: str | None = None
    severity: ExtractionSeverity
    message: str = Field(min_length=1)


class ExtractionSummary(BaseModel):
    """Accounting and acceptance state for one staging extraction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_count: int = Field(ge=0)
    extracted_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)
    blocking_exception_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    accounting_complete: bool
    inventory_accepted: bool

    @model_validator(mode="after")
    def counts_and_acceptance_must_be_consistent(self) -> "ExtractionSummary":
        accounted_count = self.extracted_count + self.excluded_count
        if accounted_count > self.candidate_count:
            raise ValueError("extracted and excluded counts cannot exceed candidates")
        if self.accounting_complete != (accounted_count == self.candidate_count):
            raise ValueError("accounting_complete must reflect candidate accounting")
        if self.inventory_accepted != (
            self.accounting_complete and self.blocking_exception_count == 0
        ):
            raise ValueError("inventory acceptance must reflect completeness and blockers")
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
    property_extraction_status: PropertyExtractionStatus = "SUCCEEDED_EMPTY"
    property_extraction_exception: str | None = None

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
    warnings: tuple[str, ...] = ()
    exceptions: tuple[ExtractionException, ...] = ()
    summary: ExtractionSummary

    @model_validator(mode="after")
    def records_must_match_snapshot_and_summary(self) -> "IfcImportBatch":
        ids = [item.representation.native_object_id for item in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate IFC GlobalId in import batch")
        if any(
            item.representation.source_snapshot_id != self.snapshot.id
            for item in self.objects
        ):
            raise ValueError("all representations must reference the batch snapshot")
        if self.summary.extracted_count != len(self.objects):
            raise ValueError("extracted_count must equal the number of staging objects")
        blocking = sum(item.severity == "BLOCKING" for item in self.exceptions)
        warning = sum(item.severity == "WARNING" for item in self.exceptions)
        if self.summary.blocking_exception_count != blocking:
            raise ValueError("blocking exception count does not match exception records")
        if self.summary.warning_count != warning:
            raise ValueError("warning count does not match exception records")
        return self


def _source_entity_id(element: Any) -> str | None:
    """Return the file-local STEP instance identifier when IfcOpenShell exposes it."""
    try:
        return f"#{element.id()}"
    except Exception:
        return None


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

    The importer first stages a bounded byte snapshot, hashes that snapshot,
    and asks IfcOpenShell to parse that exact staged file. Source-path changes
    after staging therefore cannot make the recorded hash describe different
    bytes from those parsed.

    No EngineeringObject or RepresentationLink is created automatically:
    identity reconciliation is a separate, policy-controlled operation.
    """
    source = Path(path)
    if source.suffix.lower() != ".ifc":
        raise IfcImportError("IFC_STEP_FILE_REQUIRED")
    if not source.is_file():
        raise IfcImportError("IFC_SOURCE_NOT_FOUND")

    try:
        with source.open("rb") as stream:
            source_bytes = stream.read(MAX_IFC_FILE_BYTES + 1)
    except OSError as exc:
        raise IfcImportError("IFC_SOURCE_READ_FAILED") from exc

    if not source_bytes:
        raise IfcImportError("IFC_SOURCE_EMPTY")
    if len(source_bytes) > MAX_IFC_FILE_BYTES:
        raise IfcImportError("IFC_SOURCE_EXCEEDS_SIZE_LIMIT")

    try:
        import ifcopenshell
        import ifcopenshell.util.element
    except ImportError as exc:
        raise IfcImportError(
            "IfcOpenShell is required; install tessera-engineering[ifc]"
        ) from exc

    source_hash = sha256(source_bytes).hexdigest()
    with TemporaryDirectory(prefix="tessera-ifc-") as staging_dir:
        staged_path = Path(staging_dir) / source.name
        try:
            staged_path.write_bytes(source_bytes)
            if _file_digest(staged_path) != source_hash:
                raise IfcImportError("IFC_STAGING_INTEGRITY_FAILED")
            model = ifcopenshell.open(str(staged_path))
            if _file_digest(staged_path) != source_hash:
                raise IfcImportError("IFC_STAGING_INTEGRITY_FAILED")
        except IfcImportError:
            raise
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

        elements = list(model.by_type("IfcElement"))
        elements.sort(key=lambda element: (
            getattr(element, "GlobalId", None) or "",
            element.is_a(),
            _source_entity_id(element) or "",
        ))

        exceptions: list[ExtractionException] = []
        imported: list[ImportedIfcObject] = []
        warnings: list[str] = []
        by_global_id: dict[str, list[Any]] = {}
        missing_global_id: list[Any] = []

        for element in elements:
            global_id = getattr(element, "GlobalId", None)
            if not global_id:
                missing_global_id.append(element)
            else:
                by_global_id.setdefault(str(global_id), []).append(element)

        for element in missing_global_id:
            exceptions.append(ExtractionException(
                code="MISSING_GLOBAL_ID",
                entity_type=element.is_a(),
                source_entity_id=_source_entity_id(element),
                severity="BLOCKING",
                message="IfcElement has no usable GlobalId and was excluded from staging.",
            ))

        duplicate_global_ids = {
            global_id: group
            for global_id, group in by_global_id.items()
            if len(group) > 1
        }
        for global_id, group in duplicate_global_ids.items():
            for element in group:
                exceptions.append(ExtractionException(
                    code="DUPLICATE_GLOBAL_ID",
                    entity_type=element.is_a(),
                    source_entity_id=_source_entity_id(element),
                    severity="BLOCKING",
                    message=f"GlobalId {global_id!r} occurs more than once; all conflicting instances were excluded.",
                ))

        for global_id, group in by_global_id.items():
            if len(group) != 1:
                continue
            element = group[0]
            representation_id = str(uuid5(
                NAMESPACE_URL, f"tessera:ifc:{snapshot_id}:{global_id}"
            ))
            container = ifcopenshell.util.element.get_container(element)
            container_global_id = (
                getattr(container, "GlobalId", None) if container else None
            )

            property_status: PropertyExtractionStatus
            property_exception: str | None = None
            try:
                property_sets = ifcopenshell.util.element.get_psets(
                    element, should_inherit=True
                )
                if property_sets is None:
                    property_sets = {}
                if not isinstance(property_sets, dict):
                    raise TypeError("IfcOpenShell get_psets returned a non-dictionary result")
                property_status = (
                    "SUCCEEDED_WITH_PROPERTIES" if property_sets else "SUCCEEDED_EMPTY"
                )
            except Exception as exc:
                property_sets = {}
                property_status = "FAILED"
                property_exception = type(exc).__name__
                exception = ExtractionException(
                    code="PROPERTY_SET_EXTRACTION_FAILED",
                    entity_type=element.is_a(),
                    source_entity_id=_source_entity_id(element),
                    severity="WARNING",
                    message=(
                        f"Property sets could not be extracted for GlobalId "
                        f"{global_id!r}: {type(exc).__name__}."
                    ),
                )
                exceptions.append(exception)
                warnings.append(exception.message)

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
                    observed_against_revision_id=base_revision_id,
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
                property_extraction_status=property_status,
                property_extraction_exception=property_exception,
            ))

        blocking_count = sum(item.severity == "BLOCKING" for item in exceptions)
        warning_count = sum(item.severity == "WARNING" for item in exceptions)
        excluded_count = len(elements) - len(imported)
        summary = ExtractionSummary(
            candidate_count=len(elements),
            extracted_count=len(imported),
            excluded_count=excluded_count,
            blocking_exception_count=blocking_count,
            warning_count=warning_count,
            accounting_complete=(len(imported) + excluded_count == len(elements)),
            inventory_accepted=(
                len(imported) + excluded_count == len(elements)
                and blocking_count == 0
            ),
        )

        return IfcImportBatch(
            snapshot=snapshot,
            objects=tuple(imported),
            warnings=tuple(warnings),
            exceptions=tuple(exceptions),
            summary=summary,
        )
