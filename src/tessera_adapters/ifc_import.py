"""Read-only IFC import adapter producing staging records.

The adapter never mutates the project PEG or commits a project revision.
IfcOpenShell is optional; parsing untrusted IFC files must run in a
resource-constrained worker in deployed environments.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import math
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


ADAPTER_VERSION = "0.4.0"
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


class GeometryBoundsM(BaseModel):
    """Global axis-aligned bounds of the world-coordinate mesh, in metres."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_x_m: float
    min_y_m: float
    min_z_m: float
    max_x_m: float
    max_y_m: float
    max_z_m: float
    dx_m: float = Field(ge=0)
    dy_m: float = Field(ge=0)
    dz_m: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "GeometryBoundsM":
        values = (self.min_x_m, self.min_y_m, self.min_z_m, self.max_x_m, self.max_y_m, self.max_z_m, self.dx_m, self.dy_m, self.dz_m)
        if any(not math.isfinite(v) for v in values):
            raise ValueError("geometry bounds must be finite")
        if self.max_x_m < self.min_x_m or self.max_y_m < self.min_y_m or self.max_z_m < self.min_z_m:
            raise ValueError("geometry maxima must not be below minima")
        if not math.isclose(self.dx_m, self.max_x_m - self.min_x_m, abs_tol=1e-9):
            raise ValueError("invalid dx_m")
        if not math.isclose(self.dy_m, self.max_y_m - self.min_y_m, abs_tol=1e-9):
            raise ValueError("invalid dy_m")
        if not math.isclose(self.dz_m, self.max_z_m - self.min_z_m, abs_tol=1e-9):
            raise ValueError("invalid dz_m")
        return self


class ImportedIfcObject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    representation: Representation
    object_type: str = Field(min_length=1)
    name: str | None = None
    description: str | None = None
    tag: str | None = None
    predefined_type: str | None = None
    step_entity_id: str | None = None
    spatial_container_global_id: str | None = None
    spatial_container_type: str | None = None
    is_ifc_column: bool | None = None
    property_sets: Any = Field(default_factory=dict)
    property_extraction_status: Literal[
        "SUCCEEDED_WITH_PROPERTIES", "SUCCEEDED_EMPTY", "PARTIAL", "FAILED"
    ] = "SUCCEEDED_EMPTY"
    placement_matrix_m: tuple[tuple[float, float, float, float], ...] | None = None
    placement_status: Literal["EXTRACTED", "NOT_PRESENT", "FAILED", "WITHHELD_UNKNOWN_UNITS"] = "NOT_PRESENT"
    geometry_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    geometry_status: Literal["EXTRACTED", "NO_REPRESENTATION", "FAILED", "WITHHELD_UNKNOWN_UNITS"] = "NO_REPRESENTATION"
    geometry_bounds_m: GeometryBoundsM | None = None
    geometry_bounds_status: Literal["EXTRACTED", "NO_REPRESENTATION", "FAILED", "WITHHELD_UNKNOWN_UNITS"] = "NO_REPRESENTATION"
    representation_identifiers: tuple[str, ...] = ()
    representation_provenance_status: Literal["EXTRACTED", "NOT_PRESENT", "FAILED"] = "NOT_PRESENT"
    mesh_vertex_count: int | None = Field(default=None, ge=0)
    mesh_triangle_count: int | None = Field(default=None, ge=0)
    mesh_degenerate_triangle_count: int | None = Field(default=None, ge=0)
    mesh_validation_status: Literal["VALID", "VALID_WITH_DEGENERATE_TRIANGLES", "FAILED", "NOT_PRESENT", "WITHHELD_UNKNOWN_UNITS"] = "NOT_PRESENT"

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
    source_length_unit_name: str | None = None
    length_unit_to_metre: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    unit_extraction_status: Literal["EXTRACTED", "FAILED"] = "FAILED"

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
    """Return a file-local diagnostic identifier without trusting entity access."""
    try:
        instance_id = element.id()
    except Exception:
        return None
    return f"#{instance_id}" if instance_id else None


def _candidate_global_id(element: Any) -> tuple[str | None, bool]:
    """Read GlobalId once; the boolean distinguishes access failure from absence."""
    try:
        value = getattr(element, "GlobalId", None)
    except Exception:
        return None, True
    return (str(value) if value else None), False


def _candidate_entity_type(element: Any) -> str | None:
    """Resolve the IFC schema entity name once, returning None on parser failure."""
    try:
        value = element.is_a()
    except Exception:
        return None
    return str(value) if value else None


def _optional_metadata(
    element: Any,
    attribute: str,
    *,
    entity_type: str,
    source_entity_id: str | None,
    exceptions: list[ExtractionException],
) -> Any:
    """Read optional metadata once; preserve the object and report accessor failures."""
    try:
        return getattr(element, attribute, None)
    except Exception as exc:
        exceptions.append(ExtractionException(
            code="OPTIONAL_METADATA_EXTRACTION_FAILED",
            entity_type=entity_type,
            source_entity_id=source_entity_id,
            severity="WARNING",
            message=f"Optional IFC metadata field {attribute} could not be read ({type(exc).__name__}).",
        ))
        return None


def _extract_length_unit(model: Any) -> tuple[str | None, float | None, str | None]:
    """Return source length-unit label, SI scale, and a stable failure code."""
    try:
        from ifcopenshell.util.unit import calculate_unit_scale, get_project_unit
        scale = float(calculate_unit_scale(model))
        unit = get_project_unit(model, "LENGTHUNIT")
        if not math.isfinite(scale) or scale <= 0 or unit is None:
            raise ValueError("missing or invalid project length unit")
        prefix = getattr(unit, "Prefix", None)
        name = str(getattr(unit, "Name", "UNKNOWN"))
        return (f"{prefix}{name}" if prefix else name), scale, None
    except Exception:
        return None, None, "LENGTH_UNIT_EXTRACTION_FAILED"


def _extract_placement(element: Any, length_scale: float) -> tuple[Any, str, bool]:
    """Extract a finite 4x4 placement matrix with translation normalized to metres."""
    try:
        placement = getattr(element, "ObjectPlacement", None)
        if placement is None:
            return None, "NOT_PRESENT", False
        from ifcopenshell.util.placement import get_local_placement
        raw = get_local_placement(placement)
        matrix = tuple(
            tuple(float(raw[i][j]) * (length_scale if j == 3 and i < 3 else 1.0)
                  for j in range(4))
            for i in range(4)
        )
        if any(not math.isfinite(value) for row in matrix for value in row):
            raise ValueError("non-finite placement")
        return matrix, "EXTRACTED", False
    except Exception:
        return None, "FAILED", True


def _extract_representation_identifiers(element: Any) -> tuple[tuple[str, ...], str, bool]:
    """Preserve IFC representation identifiers without assigning engineering meaning."""
    try:
        product_representation = getattr(element, "Representation", None)
        if product_representation is None:
            return (), "NOT_PRESENT", False
        representations = getattr(product_representation, "Representations", None)
        if representations is None:
            return (), "FAILED", True
        identifiers = []
        for representation in representations:
            identifier = getattr(representation, "RepresentationIdentifier", None)
            if identifier is not None and str(identifier).strip():
                identifiers.append(str(identifier).strip())
        return tuple(identifiers), "EXTRACTED", False
    except Exception:
        return (), "FAILED", True


def _extract_geometry_metadata(element: Any, ifcopenshell: Any):
    """Extract fingerprint, global SI bounds and descriptive mesh diagnostics."""
    try:
        if getattr(element, "Representation", None) is None:
            return None, "NO_REPRESENTATION", False, None, None, None, None, "NOT_PRESENT"
        import ifcopenshell.geom as ifc_geom
        settings = ifc_geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)
        # IfcOpenShell geometry output is SI metres by default.
        settings.set(settings.CONVERT_BACK_UNITS, False)
        shape = ifc_geom.create_shape(settings, element)
        geometry = shape.geometry
        vertices, faces = list(geometry.verts), list(geometry.faces)
        if len(vertices) % 3 or len(faces) % 3 or not vertices or not faces:
            raise ValueError("invalid or empty tessellation")
        points = [tuple(float(vertices[i + j]) for j in range(3)) for i in range(0, len(vertices), 3)]
        if any(not math.isfinite(v) for point in points for v in point):
            raise ValueError("non-finite geometry coordinate")

        triangles = []
        degenerate_count = 0
        for i in range(0, len(faces), 3):
            indices = []
            for raw_index in faces[i:i + 3]:
                numeric_index = float(raw_index)
                if not math.isfinite(numeric_index) or not numeric_index.is_integer():
                    raise ValueError("non-integer mesh index")
                indices.append(int(numeric_index))
            if any(index < 0 or index >= len(points) for index in indices):
                raise ValueError("invalid mesh index")
            a, b, c = (points[index] for index in indices)
            ab = tuple(b[j] - a[j] for j in range(3))
            ac = tuple(c[j] - a[j] for j in range(3))
            cross = (ab[1]*ac[2]-ab[2]*ac[1], ab[2]*ac[0]-ab[0]*ac[2], ab[0]*ac[1]-ab[1]*ac[0])
            if sum(v*v for v in cross) <= 1e-24:
                degenerate_count += 1
            triangles.append(tuple(sorted(tuple(round(v, 9) for v in p) for p in (a, b, c))))

        minima = tuple(min(point[axis] for point in points) for axis in range(3))
        maxima = tuple(max(point[axis] for point in points) for axis in range(3))
        bounds = GeometryBoundsM(
            min_x_m=minima[0], min_y_m=minima[1], min_z_m=minima[2],
            max_x_m=maxima[0], max_y_m=maxima[1], max_z_m=maxima[2],
            dx_m=maxima[0]-minima[0], dy_m=maxima[1]-minima[1], dz_m=maxima[2]-minima[2],
        )
        canonical = {
            "vertices": sorted(tuple(round(v, 9) for v in p) for p in points),
            "triangles": sorted(triangles), "length_unit": "m",
        }
        digest = sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        status = "VALID_WITH_DEGENERATE_TRIANGLES" if degenerate_count else "VALID"
        return digest, "EXTRACTED", False, bounds, len(points), len(faces)//3, degenerate_count, status
    except Exception:
        return None, "FAILED", True, None, None, None, None, "FAILED"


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

    source_unit_name, length_scale, unit_error = _extract_length_unit(model)
    if length_scale is None:
        length_scale = 1.0  # placement rotation remains usable; geometry hash is withheld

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
    # Read fragile IfcOpenShell entity attributes once and normalize failures.
    candidates: list[tuple[Any, str | None, bool, str | None, str | None]] = []
    for element in elements:
        global_id, global_id_read_failed = _candidate_global_id(element)
        entity_type = _candidate_entity_type(element)
        candidates.append((
            element, global_id, global_id_read_failed,
            entity_type, _step_entity_id(element),
        ))
    candidates.sort(key=lambda row: (row[1] or "", row[4] or ""))

    # Do not choose an arbitrary winner when duplicate native identities exist.
    id_counts: dict[str, int] = {}
    for _, global_id, _, _, _ in candidates:
        if global_id:
            id_counts[global_id] = id_counts.get(global_id, 0) + 1

    imported: list[ImportedIfcObject] = []
    exceptions: list[ExtractionException] = []
    if unit_error:
        exceptions.append(ExtractionException(
            code=unit_error, entity_type="IfcProject", source_entity_id=None,
            severity="WARNING",
            message="Project length unit could not be resolved; geometry fingerprints are withheld.",
        ))
    excluded_count = 0

    for element, global_id, global_id_read_failed, entity_type, step_id in candidates:
        safe_entity_type = entity_type or "IfcElement"

        if global_id_read_failed:
            excluded_count += 1
            exceptions.append(ExtractionException(
                code="GLOBAL_ID_EXTRACTION_FAILED",
                entity_type=safe_entity_type,
                source_entity_id=step_id,
                severity="BLOCKING",
                message="IfcOpenShell could not read the entity GlobalId; no representation was created.",
            ))
            continue

        if not global_id:
            excluded_count += 1
            exceptions.append(ExtractionException(
                code="MISSING_GLOBAL_ID",
                entity_type=safe_entity_type,
                source_entity_id=step_id,
                severity="BLOCKING",
                message="IfcElement has no usable GlobalId; no representation was created.",
            ))
            continue

        if id_counts[global_id] > 1:
            excluded_count += 1
            exceptions.append(ExtractionException(
                code="DUPLICATE_GLOBAL_ID",
                entity_type=safe_entity_type,
                source_entity_id=step_id,
                severity="BLOCKING",
                message=f"GlobalId {global_id!r} occurs more than once; all occurrences were excluded.",
            ))
            continue

        if entity_type is None:
            excluded_count += 1
            exceptions.append(ExtractionException(
                code="ENTITY_TYPE_EXTRACTION_FAILED",
                entity_type="IfcElement",
                source_entity_id=step_id,
                severity="BLOCKING",
                message="IfcOpenShell could not resolve the IFC schema entity type; no representation was created.",
            ))
            continue

        representation_id = str(uuid5(
            NAMESPACE_URL, f"tessera:ifc:{snapshot_id}:{global_id}"
        ))
        try:
            container = ifcopenshell.util.element.get_container(element)
            container_global_id = getattr(container, "GlobalId", None) if container else None
            container_type = _candidate_entity_type(container) if container else None
            if container is not None and container_type is None:
                exceptions.append(ExtractionException(
                    code="SPATIAL_CONTAINER_TYPE_EXTRACTION_FAILED",
                    entity_type=entity_type,
                    source_entity_id=step_id,
                    severity="WARNING",
                    message="Spatial container was found but its IFC schema type could not be resolved.",
                ))
        except Exception as exc:
            container_global_id = None
            container_type = None
            exceptions.append(ExtractionException(
                code="SPATIAL_CONTAINER_EXTRACTION_FAILED",
                entity_type=entity_type,
                source_entity_id=step_id,
                severity="WARNING",
                message=f"Spatial-container extraction failed: {type(exc).__name__}.",
            ))

        try:
            is_ifc_column = bool(element.is_a("IfcColumn"))
        except Exception as exc:
            is_ifc_column = None
            exceptions.append(ExtractionException(
                code="COLUMN_CLASSIFICATION_FAILED",
                entity_type=entity_type,
                source_entity_id=step_id,
                severity="WARNING",
                message=f"IFC schema subtype classification failed: {type(exc).__name__}.",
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

        name = _optional_metadata(
            element, "Name", entity_type=entity_type,
            source_entity_id=step_id, exceptions=exceptions,
        )
        description = _optional_metadata(
            element, "Description", entity_type=entity_type,
            source_entity_id=step_id, exceptions=exceptions,
        )
        tag = _optional_metadata(
            element, "Tag", entity_type=entity_type,
            source_entity_id=step_id, exceptions=exceptions,
        )
        predefined = _optional_metadata(
            element, "PredefinedType", entity_type=entity_type,
            source_entity_id=step_id, exceptions=exceptions,
        )
        if unit_error:
            placement_matrix, placement_status, placement_failed = None, "WITHHELD_UNKNOWN_UNITS", False
        else:
            placement_matrix, placement_status, placement_failed = _extract_placement(element, length_scale)
        if placement_failed:
            exceptions.append(ExtractionException(
                code="OBJECT_PLACEMENT_EXTRACTION_FAILED", entity_type=entity_type,
                source_entity_id=step_id, severity="WARNING",
                message="Object placement could not be resolved; no normalized placement was recorded.",
            ))
        representation_identifiers, representation_provenance_status, provenance_failed = (
            _extract_representation_identifiers(element)
        )
        if provenance_failed:
            exceptions.append(ExtractionException(
                code="REPRESENTATION_PROVENANCE_EXTRACTION_FAILED",
                entity_type=entity_type, source_entity_id=step_id,
                severity="WARNING",
                message="IFC representation identifiers could not be extracted.",
            ))
        if unit_error:
            has_representation = getattr(element, "Representation", None) is not None
            geometry_fingerprint = None
            geometry_status = "WITHHELD_UNKNOWN_UNITS" if has_representation else "NO_REPRESENTATION"
            geometry_bounds = None
            geometry_bounds_status = geometry_status
            mesh_vertex_count = mesh_triangle_count = mesh_degenerate_triangle_count = None
            mesh_validation_status = "WITHHELD_UNKNOWN_UNITS" if has_representation else "NOT_PRESENT"
            geometry_failed = False
        else:
            (
                geometry_fingerprint, geometry_status, geometry_failed,
                geometry_bounds, mesh_vertex_count, mesh_triangle_count,
                mesh_degenerate_triangle_count, mesh_validation_status,
            ) = _extract_geometry_metadata(element, ifcopenshell)
            geometry_bounds_status = geometry_status
        if geometry_failed:
            exceptions.append(ExtractionException(
                code="GEOMETRY_EXTRACTION_FAILED", entity_type=entity_type,
                source_entity_id=step_id, severity="WARNING",
                message="Geometry tessellation, validation or canonicalization failed; geometry metadata withheld.",
            ))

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
                external_name=name,
                observed_against_revision_id=base_revision_id,
            ),
            object_type=entity_type,
            name=name,
            description=description,
            tag=tag,
            predefined_type=(
                str(predefined) if predefined not in (None, "NOTDEFINED") else None
            ),
            step_entity_id=step_id,
            spatial_container_global_id=container_global_id,
            spatial_container_type=container_type,
            is_ifc_column=is_ifc_column,
            property_sets=property_sets,
            property_extraction_status=property_status,
            placement_matrix_m=placement_matrix,
            placement_status=placement_status,
            geometry_fingerprint=geometry_fingerprint,
            geometry_status=geometry_status,
            geometry_bounds_m=geometry_bounds,
            geometry_bounds_status=geometry_bounds_status,
            representation_identifiers=representation_identifiers,
            representation_provenance_status=representation_provenance_status,
            mesh_vertex_count=mesh_vertex_count,
            mesh_triangle_count=mesh_triangle_count,
            mesh_degenerate_triangle_count=mesh_degenerate_triangle_count,
            mesh_validation_status=mesh_validation_status,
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
        warnings=tuple(item.code for item in exceptions if item.severity == "WARNING"),
        source_length_unit_name=source_unit_name,
        length_unit_to_metre=(length_scale if unit_error is None else None),
        unit_extraction_status=("EXTRACTED" if unit_error is None else "FAILED"),
    )
