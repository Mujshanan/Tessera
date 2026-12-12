"""Deterministic structural-column inventory over IFC staging records.

This module classifies IFC entities by schema inheritance metadata captured by
the importer. It does not infer columns from names, tags, geometry, or verticality,
and it does not create canonical EngineeringObjects or approve engineering data.
"""
from __future__ import annotations

from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tessera_adapters.ifc_import import IfcImportBatch


class StructuralColumnCandidate(BaseModel):
    """Reviewable IFC column row tied to one immutable source snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    engineering_candidate_id: str = Field(min_length=1)
    source_snapshot_id: str = Field(min_length=1)
    ifc_global_id: str = Field(min_length=1)
    step_entity_id: str | None = None
    ifc_entity_type: str = Field(min_length=1)
    name: str | None = None
    tag: str | None = None
    predefined_type: str | None = None
    storey_global_id: str | None = None
    property_extraction_status: Literal[
        "SUCCEEDED_WITH_PROPERTIES", "SUCCEEDED_EMPTY", "PARTIAL", "FAILED"
    ]
    classification_method: Literal["IFC_SCHEMA_IS_A"] = "IFC_SCHEMA_IS_A"
    review_status: Literal["UNREVIEWED", "REVIEWED"] = "UNREVIEWED"


class StructuralColumnInventorySummary(BaseModel):
    """Reconciled classification counts over the source IfcElement population."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    non_column_count: int = Field(ge=0)
    unknown_classification_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)

    @model_validator(mode="after")
    def candidate_counts_reconcile(self) -> "StructuralColumnInventorySummary":
        accounted = (
            self.column_count
            + self.non_column_count
            + self.unknown_classification_count
            + self.excluded_count
        )
        if self.candidate_count != accounted:
            raise ValueError("candidate count must equal classified plus unknown plus excluded")
        return self

    @property
    def classification_complete(self) -> bool:
        return self.unknown_classification_count == 0 and self.excluded_count == 0


class StructuralColumnInventory(BaseModel):
    """Deterministic schedule output; not a design check or approval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: str = Field(min_length=1)
    source_snapshot_id: str = Field(min_length=1)
    source_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_extraction_accepted: bool
    records: tuple[StructuralColumnCandidate, ...]
    summary: StructuralColumnInventorySummary

    @model_validator(mode="after")
    def records_match_summary(self) -> "StructuralColumnInventory":
        if len(self.records) != self.summary.column_count:
            raise ValueError("column_count must match inventory records")
        if any(row.source_snapshot_id != self.source_snapshot_id for row in self.records):
            raise ValueError("every inventory row must reference the source snapshot")
        ids = [row.ifc_global_id for row in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("IFC GlobalIds must be unique in the column inventory")
        return self

    @property
    def inventory_accepted(self) -> bool:
        """Extraction and classification are complete; this is not engineering approval."""
        return (
            self.source_extraction_accepted
            and self.summary.classification_complete
        )


def build_structural_column_inventory(
    batch: IfcImportBatch,
) -> StructuralColumnInventory:
    """Build a stable column schedule from an immutable IFC staging batch.

    Candidate IDs are derived from the source content hash and IFC GlobalId,
    so re-importing identical bytes yields the same candidate identity even
    though each import has a distinct snapshot record.
    """
    columns = []
    non_column_count = 0
    unknown_count = 0

    for item in batch.objects:
        if item.is_ifc_column is True:
            global_id = item.representation.native_object_id
            candidate_id = str(uuid5(
                NAMESPACE_URL,
                f"tessera:ifc-column:{batch.snapshot.source_file_sha256}:{global_id}",
            ))
            columns.append(StructuralColumnCandidate(
                engineering_candidate_id=candidate_id,
                source_snapshot_id=batch.snapshot.id,
                ifc_global_id=global_id,
                step_entity_id=item.step_entity_id,
                ifc_entity_type=item.object_type,
                name=item.name,
                tag=item.tag,
                predefined_type=item.predefined_type,
                storey_global_id=(
                    item.spatial_container_global_id
                    if item.spatial_container_type == "IfcBuildingStorey"
                    else None
                ),
                property_extraction_status=item.property_extraction_status,
            ))
        elif item.is_ifc_column is False:
            non_column_count += 1
        else:
            unknown_count += 1

    columns.sort(key=lambda row: row.ifc_global_id)
    summary = StructuralColumnInventorySummary(
        candidate_count=batch.summary.candidate_count,
        column_count=len(columns),
        non_column_count=non_column_count,
        unknown_classification_count=unknown_count,
        excluded_count=batch.summary.excluded_count,
    )
    return StructuralColumnInventory(
        project_id=batch.snapshot.project_id,
        source_snapshot_id=batch.snapshot.id,
        source_file_sha256=batch.snapshot.source_file_sha256,
        source_extraction_accepted=batch.inventory_accepted,
        records=tuple(columns),
        summary=summary,
    )
