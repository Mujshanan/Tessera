"""Canonical engineering-object and external-representation contracts.

These records separate Tessera engineering identity from native application
identities. Records are deeply immutable value objects; persistence and
revision lifecycle remain owned by the project version store.
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Literal

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, field_serializer,
    field_validator, model_validator,
)


def _freeze_json_value(value: Any) -> Any:
    """Recursively freeze a JSON value so nested mutation cannot bypass revisions."""
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("JSON object keys must be strings")
        return MappingProxyType({
            key: _freeze_json_value(item) for key, item in value.items()
        })
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json_value(item) for item in value)
    return value


def _thaw_json_value(value: Any) -> Any:
    """Return ordinary JSON containers for serialization and API responses."""
    if isinstance(value, Mapping):
        return {key: _thaw_json_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json_value(item) for item in value]
    return value


def _validate_and_freeze_json(value: Any) -> Any:
    try:
        json.dumps(value, allow_nan=False, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("value must be finite JSON-compatible data") from exc
    return _freeze_json_value(value)


class FrozenContract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class EngineeringObject(FrozenContract):
    id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    object_type: Literal[
        "structural_column", "structural_beam", "structural_brace",
        "connection", "foundation", "slab", "wall", "other",
    ]
    mark: str = Field(min_length=1)
    name: str | None = None
    classification: str | None = None
    lifecycle_state: Literal["active", "replaced", "retired"] = "active"
    created_revision_id: str = Field(min_length=1)
    retired_revision_id: str | None = None
    created_at: AwareDatetime


class Representation(FrozenContract):
    id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    application: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    native_object_id: str = Field(min_length=1)
    native_object_type: str = Field(min_length=1)
    source_snapshot_id: str = Field(min_length=1)
    external_parent_id: str | None = None
    external_name: str | None = None
    first_seen_revision_id: str = Field(min_length=1)
    last_seen_revision_id: str | None = None


class RepresentationLink(FrozenContract):
    id: str = Field(min_length=1)
    engineering_object_id: str = Field(min_length=1)
    representation_id: str = Field(min_length=1)
    relationship: Literal[
        "physical_representation", "analytical_representation",
        "coordination_representation", "detailing_representation",
    ]
    mapping_status: Literal[
        "suggested", "confirmed", "ambiguous", "conflicted", "retired"
    ]
    mapping_method: Literal[
        "explicit", "shared_identifier", "deterministic_rule",
        "geometric_matching", "human_confirmed",
    ]
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    valid_from_revision_id: str = Field(min_length=1)
    valid_to_revision_id: str | None = None
    reviewed_by: str | None = None

    @field_validator("confidence")
    @classmethod
    def confidence_must_be_finite(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("confidence must be finite")
        return value

    @model_validator(mode="after")
    def confirmed_links_need_review_record(self) -> "RepresentationLink":
        if self.mapping_status == "confirmed" and not (
            self.reviewed_by or self.mapping_method in {"explicit", "shared_identifier"}
        ):
            raise ValueError(
                "confirmed mappings require a reviewer or an explicit stable identifier"
            )
        if self.valid_to_revision_id == self.valid_from_revision_id:
            raise ValueError("mapping validity interval must span at least one revision")
        return self


class PropertyRecord(FrozenContract):
    id: str = Field(min_length=1)
    engineering_object_id: str = Field(min_length=1)
    property_definition_id: str = Field(min_length=1)
    value: Any
    unit: str | None = None
    state: Literal[
        "imported", "assumed", "derived", "external",
        "verified", "unknown", "conflicted",
    ]
    source_type: Literal[
        "ifc", "revit", "tekla", "solver",
        "engineering_input", "calculation", "human_override",
    ]
    source_snapshot_id: str | None = None
    source_representation_id: str | None = None
    source_service_run_id: str | None = None
    valid_from_revision_id: str = Field(min_length=1)
    valid_to_revision_id: str | None = None
    validation_status: Literal[
        "not_checked", "valid", "invalid", "requires_review"
    ] = "not_checked"

    @field_validator("value", mode="before")
    @classmethod
    def value_must_be_json_compatible(cls, value: Any) -> Any:
        return _validate_and_freeze_json(value)

    @field_serializer("value")
    def serialize_value(self, value: Any) -> Any:
        return _thaw_json_value(value)


class ModelSnapshot(FrozenContract):
    id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    application: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    source_filename: str = Field(min_length=1)
    source_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_schema: str | None = None
    source_application: str | None = None
    adapter_version: str = Field(min_length=1)
    imported_at: AwareDatetime
    imported_by: str = Field(min_length=1)
    parent_snapshot_id: str | None = None
    base_revision_id: str = Field(min_length=1)
