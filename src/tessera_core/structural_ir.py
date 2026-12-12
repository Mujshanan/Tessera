"""Minimal canonical structural IR for the first interoperability benchmark.

This module defines a solver-independent, immutable planar-truss data contract.
It deliberately does not infer structural adequacy, stability, design-code
compliance, or physical-to-analytical correspondence from imported BIM data.
"""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _finite_number(value: object) -> float:
    """Accept finite numeric scalars, rejecting booleans and numeric strings."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("value must be a numeric scalar")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("value must be finite")
    return result


class StructuralIRRecord(BaseModel):
    """Base class for immutable, strict structural IR records."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class StructuralNode2D(StructuralIRRecord):
    id: str = Field(min_length=1)
    x_m: float
    y_m: float

    @field_validator("x_m", "y_m", mode="before")
    @classmethod
    def coordinates_must_be_finite(cls, value: object) -> float:
        return _finite_number(value)


class StructuralMaterial(StructuralIRRecord):
    id: str = Field(min_length=1)
    elastic_modulus_pa: float = Field(gt=0)
    density_kg_m3: float = Field(ge=0)

    @field_validator("elastic_modulus_pa", "density_kg_m3", mode="before")
    @classmethod
    def material_values_must_be_finite(cls, value: object) -> float:
        return _finite_number(value)


class StructuralSection2D(StructuralIRRecord):
    id: str = Field(min_length=1)
    area_m2: float = Field(gt=0)

    @field_validator("area_m2", mode="before")
    @classmethod
    def area_must_be_finite(cls, value: object) -> float:
        return _finite_number(value)


class StructuralMember2D(StructuralIRRecord):
    """Two-node axial truss member; bending and releases are out of scope."""

    id: str = Field(min_length=1)
    node_i: str = Field(min_length=1)
    node_j: str = Field(min_length=1)
    material_id: str = Field(min_length=1)
    section_id: str = Field(min_length=1)


class StructuralSupport2D(StructuralIRRecord):
    node_id: str = Field(min_length=1)
    fix_x: bool
    fix_y: bool

    @model_validator(mode="after")
    def support_must_constrain_a_degree_of_freedom(self) -> "StructuralSupport2D":
        if not self.fix_x and not self.fix_y:
            raise ValueError("a support must constrain at least one translational DOF")
        return self


class StructuralNodalLoad2D(StructuralIRRecord):
    node_id: str = Field(min_length=1)
    fx_n: float = 0.0
    fy_n: float = 0.0

    @field_validator("fx_n", "fy_n", mode="before")
    @classmethod
    def load_components_must_be_finite(cls, value: object) -> float:
        return _finite_number(value)


class StructuralLoadCase2D(StructuralIRRecord):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    nodal_loads: tuple[StructuralNodalLoad2D, ...] = ()

    @model_validator(mode="after")
    def no_duplicate_node_load_records(self) -> "StructuralLoadCase2D":
        node_ids = [load.node_id for load in self.nodal_loads]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("a load case may contain at most one nodal load record per node")
        return self


class StructuralModel2D(StructuralIRRecord):
    """Canonical SI planar-truss model for TSIAB-01 phase A."""

    schema_version: Literal["TESSERA-STRUCTURAL-IR-0.1"] = Field(
        default="TESSERA-STRUCTURAL-IR-0.1", alias="schema"
    )
    model_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    revision_id: str = Field(min_length=1)
    model_type: Literal["PLANAR_TRUSS"] = "PLANAR_TRUSS"
    coordinate_system: Literal["GLOBAL_CARTESIAN"] = "GLOBAL_CARTESIAN"
    units: Literal["SI"] = "SI"
    nodes: tuple[StructuralNode2D, ...]
    materials: tuple[StructuralMaterial, ...]
    sections: tuple[StructuralSection2D, ...]
    members: tuple[StructuralMember2D, ...]
    supports: tuple[StructuralSupport2D, ...]
    load_cases: tuple[StructuralLoadCase2D, ...]

    @model_validator(mode="after")
    def validate_model_references(self) -> "StructuralModel2D":
        collections = {
            "node": [item.id for item in self.nodes],
            "material": [item.id for item in self.materials],
            "section": [item.id for item in self.sections],
            "member": [item.id for item in self.members],
            "load case": [item.id for item in self.load_cases],
        }
        for label, identifiers in collections.items():
            if len(identifiers) != len(set(identifiers)):
                raise ValueError(f"{label} identifiers must be unique")

        if not self.nodes or not self.members:
            raise ValueError("a structural model requires nodes and members")
        if not self.materials or not self.sections:
            raise ValueError("a structural model requires materials and sections")
        if not self.supports:
            raise ValueError("a structural model requires explicit support conditions")
        if not self.load_cases:
            raise ValueError("a structural model requires at least one load case")

        node_ids = set(collections["node"])
        material_ids = set(collections["material"])
        section_ids = set(collections["section"])

        nodes_by_id = {node.id: node for node in self.nodes}
        for member in self.members:
            if member.node_i not in node_ids or member.node_j not in node_ids:
                raise ValueError(f"member {member.id!r} references an unknown node")
            if member.node_i == member.node_j:
                raise ValueError(f"member {member.id!r} cannot connect a node to itself")
            node_i = nodes_by_id[member.node_i]
            node_j = nodes_by_id[member.node_j]
            if node_i.x_m == node_j.x_m and node_i.y_m == node_j.y_m:
                raise ValueError(f"member {member.id!r} has zero geometric length")
            if member.material_id not in material_ids:
                raise ValueError(f"member {member.id!r} references an unknown material")
            if member.section_id not in section_ids:
                raise ValueError(f"member {member.id!r} references an unknown section")

        support_nodes = [support.node_id for support in self.supports]
        if len(support_nodes) != len(set(support_nodes)):
            raise ValueError("a model may contain at most one support record per node")
        if any(node_id not in node_ids for node_id in support_nodes):
            raise ValueError("support references an unknown node")

        for load_case in self.load_cases:
            if any(load.node_id not in node_ids for load in load_case.nodal_loads):
                raise ValueError(f"load case {load_case.id!r} references an unknown node")

        return self

    def to_json_dict(self) -> dict:
        """Return a JSON-compatible representation with explicit SI field names."""
        return self.model_dump(mode="json", by_alias=True)
