"""Revision-aware physical-to-analytical representation mapping contracts.

A mapping group represents a relationship between one or more physical
representations and one or more analytical objects. It records identity and
review provenance; it does not establish geometric or engineering equivalence.
"""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FrozenContract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PhysicalRepresentationRef(FrozenContract):
    representation_id: str = Field(min_length=1)
    source_snapshot_id: str = Field(min_length=1)
    native_object_id: str = Field(min_length=1)
    native_object_type: str = Field(min_length=1)


class AnalyticalObjectRef(FrozenContract):
    object_id: str = Field(min_length=1)
    object_type: Literal["node", "member"]
    analytical_model_id: str = Field(min_length=1)
    model_revision_id: str = Field(min_length=1)


class RepresentationMapping(FrozenContract):
    """One reviewed mapping group; cardinality is derived from its endpoints."""

    id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    physical_representations: tuple[PhysicalRepresentationRef, ...]
    analytical_objects: tuple[AnalyticalObjectRef, ...]
    mapping_status: Literal["proposed", "confirmed", "ambiguous", "conflicted", "retired"] = "proposed"
    mapping_method: Literal[
        "explicit", "shared_identifier", "deterministic_rule",
        "geometric_matching", "human_confirmed",
    ]
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_refs: tuple[str, ...] = ()
    valid_from_revision_id: str = Field(min_length=1)
    valid_to_revision_id: str | None = None
    reviewed_by: str | None = None

    @model_validator(mode="after")
    def validate_mapping_contract(self) -> "RepresentationMapping":
        if not self.physical_representations:
            raise ValueError("mapping requires at least one physical representation")
        if not self.analytical_objects:
            raise ValueError("mapping requires at least one analytical object")
        physical_ids = [item.representation_id for item in self.physical_representations]
        if len(physical_ids) != len(set(physical_ids)):
            raise ValueError("physical representation IDs must be unique")
        native_ids = [item.native_object_id for item in self.physical_representations]
        if len(native_ids) != len(set(native_ids)):
            raise ValueError("native physical object IDs must be unique within a mapping")
        snapshots = {item.source_snapshot_id for item in self.physical_representations}
        if len(snapshots) != 1:
            raise ValueError("one mapping group must reference exactly one source snapshot")
        analytical_keys = [
            (item.analytical_model_id, item.object_type, item.object_id)
            for item in self.analytical_objects
        ]
        if len(analytical_keys) != len(set(analytical_keys)):
            raise ValueError("analytical object references must be unique")
        if self.mapping_status == "confirmed" and not (
            self.reviewed_by
            or self.mapping_method in {"explicit", "shared_identifier"}
        ):
            raise ValueError(
                "confirmed mappings require a reviewer or explicit stable identifier"
            )
        if self.valid_to_revision_id == self.valid_from_revision_id:
            raise ValueError("mapping validity interval must span at least one revision")
        if len(self.evidence_refs) != len(set(self.evidence_refs)):
            raise ValueError("evidence references must be unique")
        return self

    @property
    def cardinality(self) -> Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]:
        physical_count = len(self.physical_representations)
        analytical_count = len(self.analytical_objects)
        if physical_count == 1 and analytical_count == 1:
            return "one_to_one"
        if physical_count == 1:
            return "one_to_many"
        if analytical_count == 1:
            return "many_to_one"
        return "many_to_many"


def invalidate_mappings(
    mappings: tuple[RepresentationMapping, ...],
    *,
    changed_representation_ids: frozenset[str] = frozenset(),
    changed_analytical_object_ids: frozenset[str] = frozenset(),
    new_revision_id: str,
) -> tuple[RepresentationMapping, ...]:
    """Retire affected active mappings without rebinding or re-certifying them."""
    if not new_revision_id.strip():
        raise ValueError("new_revision_id must not be blank")
    updated = []
    for mapping in mappings:
        physical_ids = {item.representation_id for item in mapping.physical_representations}
        analytical_ids = {item.object_id for item in mapping.analytical_objects}
        affected = bool(
            physical_ids & changed_representation_ids
            or analytical_ids & changed_analytical_object_ids
        )
        active = mapping.mapping_status != "retired" and mapping.valid_to_revision_id is None
        if affected and active:
            if mapping.valid_from_revision_id == new_revision_id:
                raise ValueError("cannot invalidate a mapping in the same revision it was created")
            updated.append(mapping.model_copy(update={
                "mapping_status": "retired",
                "valid_to_revision_id": new_revision_id,
            }))
        else:
            updated.append(mapping)
    return tuple(updated)
