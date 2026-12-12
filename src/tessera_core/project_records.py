"""Versioned structural-project lifecycle records.

Records are immutable Pydantic contracts. Updates are represented by new records
or project revisions; this module deliberately contains no persistence logic.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
import json
from types import MappingProxyType
from typing import Any, Literal

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, field_serializer,
    field_validator,
)


def _freeze_json(value: Any) -> Any:
    """Validate and recursively freeze a JSON object."""
    try:
        json.dumps(value, allow_nan=False, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("value must be finite JSON-compatible data") from exc
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("JSON object keys must be strings")
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _now() -> datetime:
    return datetime.now(timezone.utc)




class RecordBase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    created_at: AwareDatetime = Field(default_factory=_now)
    created_by: str = Field(min_length=1)


class ProjectRecord(RecordBase):
    name: str = Field(min_length=1)
    client_name: str | None = None
    site_location: str | None = None
    description: str | None = None
    lifecycle_status: Literal["active", "on_hold", "completed", "archived"] = "active"
    schema_version: Literal["1.0"] = "1.0"

class StructuralElementRecord(RecordBase):
    reference: str = Field(min_length=1)
    element_type: Literal[
        "reinforced_concrete_column", "reinforced_concrete_beam",
        "steel_column", "steel_beam", "brace", "slab", "wall",
        "foundation", "connection", "other",
    ]
    level: str | None = None
    grid_reference: str | None = None
    attributes: dict[str, object] = Field(default_factory=dict, validate_default=True)
    lifecycle_status: Literal["active", "replaced", "retired"] = "active"

    @field_validator("attributes")
    @classmethod
    def attributes_are_frozen_json(cls, value: dict[str, object]) -> Any:
        return _freeze_json(value)

    @field_serializer("attributes")
    def serialize_attributes(self, value: Any) -> Any:
        return _thaw_json(value)


class DocumentRevisionRecord(RecordBase):
    document_id: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    document_type: Literal[
        "drawing", "specification", "report", "calculation",
        "method_statement", "other",
    ]
    title: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["draft", "in_review", "approved", "released", "superseded"]
    supersedes_revision_id: str | None = None
    related_element_ids: tuple[str, ...] = ()
    evidence_id: str | None = None


class CalculationRevisionRecord(RecordBase):
    calculation_id: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    calculation_type: str = Field(min_length=1)
    input_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    supersedes_revision_id: str | None = None
    status: Literal[
        "draft", "computed", "verified", "in_review", "approved", "superseded"
    ] = "draft"
    related_element_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()


class InspectionRecord(RecordBase):
    element_id: str = Field(min_length=1)
    drawing_revision_id: str = Field(min_length=1)
    inspection_type: Literal[
        "reinforcement", "formwork", "concrete_pre_pour",
        "concrete_post_pour", "steel_erection", "general",
    ]
    status: Literal[
        "planned", "requested", "in_progress", "submitted",
        "accepted", "rejected", "reinspection_required", "closed",
    ] = "planned"
    measurements: dict[str, object] = Field(default_factory=dict, validate_default=True)
    evidence_ids: tuple[str, ...] = ()

    @field_validator("measurements")
    @classmethod
    def measurements_are_frozen_json(cls, value: dict[str, object]) -> Any:
        return _freeze_json(value)

    @field_serializer("measurements")
    def serialize_measurements(self, value: Any) -> Any:
        return _thaw_json(value)


class SiteObservationRecord(RecordBase):
    element_id: str = Field(min_length=1)
    inspection_id: str | None = None
    drawing_revision_id: str = Field(min_length=1)
    observation_type: str = Field(min_length=1)
    description: str = Field(min_length=1)
    evidence_ids: tuple[str, ...] = ()
    requires_engineering_assessment: bool = True


class RFIRecord(RecordBase):
    reference: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    question: str = Field(min_length=1)
    related_element_ids: tuple[str, ...] = ()
    related_document_revision_ids: tuple[str, ...] = ()
    status: Literal["open", "assigned", "answered", "closed"] = "open"
    assigned_to: str | None = None


class NCRRecord(RecordBase):
    reference: str = Field(min_length=1)
    element_id: str = Field(min_length=1)
    observation_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    severity: Literal["minor", "major", "critical"] = "major"
    status: Literal[
        "open", "assigned", "under_assessment", "corrective_action",
        "verification", "closed",
    ] = "open"


class EngineeringDecisionRecord(RecordBase):
    subject_id: str = Field(min_length=1)
    subject_revision_id: str = Field(min_length=1)
    decision: Literal[
        "accepted", "rejected", "remedial_work_required",
        "redesign_required", "more_information_required",
    ]
    rationale: str = Field(min_length=1)
    evidence_ids: tuple[str, ...] = ()
    approved_by: str = Field(min_length=1)


class ChangeRecord(RecordBase):
    reference: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    affected_record_ids: tuple[str, ...] = ()
    impact_assessment_status: Literal[
        "not_assessed", "in_progress", "complete", "blocked"
    ] = "not_assessed"
    status: Literal["proposed", "under_review", "approved", "rejected", "implemented"] = "proposed"


class EvidenceRecord(RecordBase):
    """Immutable metadata for a content-addressed project evidence blob."""

    file_name: str = Field(min_length=1, max_length=255)
    media_type: str = Field(min_length=1, max_length=127)
    byte_size: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    related_record_ids: tuple[str, ...] = ()


class RecordDependencyRecord(RecordBase):
    """Directed dependency: downstream depends on the upstream record."""

    upstream_record_id: str = Field(min_length=1)
    downstream_record_id: str = Field(min_length=1)
    dependency_type: Literal[
        "derived_from", "references", "verified_against", "supersedes"
    ]
    rationale: str = Field(min_length=1)


class ReviewAssignmentRecord(RecordBase):
    """Assignment to review one exact immutable project-record payload."""

    subject_record_id: str = Field(min_length=1)
    subject_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    assigned_reviewer: str = Field(min_length=1)
    review_scope: Literal["engineering_check", "engineering_approval", "technical_review", "site_acceptance"]
    instructions: str | None = None


class ReviewDecisionRecord(RecordBase):
    """Immutable reviewer disposition bound to the assigned record fingerprint."""

    assignment_id: str = Field(min_length=1)
    subject_record_id: str = Field(min_length=1)
    subject_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    outcome: Literal["accepted", "rejected", "revision_requested"]
    rationale: str = Field(min_length=1)
