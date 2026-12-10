"""Solver-independent structural intermediate representation for Tessera.

The IR preserves IFC provenance and distinguishes extracted/derived values from
unreviewed AI proposals. It is an application contract, not an IFC schema.
"""
from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


ProvenanceState = Literal[
    "SOURCE_EXPLICIT",
    "DETERMINISTIC_DERIVED",
    "EXTERNALLY_MAPPED",
    "AI_PROPOSED",
    "ENGINEER_APPROVED",
]


class Provenance(StrictModel):
    state: ProvenanceState
    source_entities: list[str] = Field(default_factory=list)
    rule_id: str | None = None
    approval_id: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def validate_state_metadata(self):
        if self.state == "SOURCE_EXPLICIT" and not self.source_entities:
            raise ValueError("SOURCE_EXPLICIT provenance requires source_entities")
        if self.state == "DETERMINISTIC_DERIVED" and not self.rule_id:
            raise ValueError("DETERMINISTIC_DERIVED provenance requires rule_id")
        if self.state == "EXTERNALLY_MAPPED" and (not self.source_entities or not self.rule_id):
            raise ValueError("EXTERNALLY_MAPPED provenance requires source_entities and rule_id")
        if self.state == "ENGINEER_APPROVED" and not self.approval_id:
            raise ValueError("ENGINEER_APPROVED provenance requires approval_id")
        return self


class Project(StrictModel):
    project_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    length_unit: Literal["m", "mm", "ft", "in"]
    force_unit: Literal["N", "kN", "lbf", "kip"]
    stress_unit: Literal["Pa", "kPa", "MPa", "GPa", "psi", "ksi"]
    coordinate_system: Literal["local_cartesian", "projected", "georeferenced"]
    origin: list[float] = Field(min_length=3, max_length=3)


class Source(StrictModel):
    format: Literal["IFC"]
    ifc_schema: str = Field(min_length=1, validation_alias="schema", serialization_alias="schema")
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_revision: str = Field(min_length=1)


class Node(StrictModel):
    id: str = Field(min_length=1)
    ifc_guid: str | None = None
    coordinates: list[float] = Field(min_length=3, max_length=3)
    provenance: Provenance


class Material(StrictModel):
    id: str = Field(min_length=1)
    material_type: Literal["STEEL", "CONCRETE", "TIMBER", "OTHER"]
    elastic_modulus_pa: float | None = Field(default=None, gt=0)
    poisson_ratio: float | None = Field(default=None, gt=-1, lt=0.5)
    density_kg_m3: float | None = Field(default=None, gt=0)
    grade: str | None = None
    provenance: Provenance


class Section(StrictModel):
    id: str = Field(min_length=1)
    section_type: Literal["GENERAL", "RECTANGULAR", "CIRCULAR", "I_SECTION", "CHANNEL", "ANGLE", "TUBE"]
    area_m2: float = Field(gt=0)
    iy_m4: float | None = Field(default=None, gt=0)
    iz_m4: float | None = Field(default=None, gt=0)
    torsional_constant_m4: float | None = Field(default=None, gt=0)
    provenance: Provenance


class Member(StrictModel):
    id: str = Field(min_length=1)
    ifc_guid: str | None = None
    member_type: Literal["BEAM", "COLUMN", "BRACE", "TRUSS", "OTHER"]
    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    section_id: str
    material_id: str
    local_axis_y: list[float] | None = Field(default=None, min_length=3, max_length=3)
    provenance: Provenance

    @model_validator(mode="after")
    def distinct_endpoints(self):
        if self.start_node == self.end_node:
            raise ValueError("Member endpoints must be different")
        return self


class Surface(StrictModel):
    id: str = Field(min_length=1)
    ifc_guid: str | None = None
    surface_type: Literal["SLAB", "WALL", "SHELL", "PLATE", "OTHER"]
    node_ids: list[str] = Field(min_length=3)
    thickness_m: float | None = Field(default=None, gt=0)
    material_id: str
    provenance: Provenance


class Connection(StrictModel):
    id: str = Field(min_length=1)
    node_id: str
    member_ids: list[str] = Field(min_length=2)
    connection_type: Literal["UNKNOWN", "PINNED", "RIGID", "SEMI_RIGID"]
    local_axis: list[float] | None = Field(default=None, min_length=3, max_length=3)
    provenance: Provenance


class StructuralSystem(StrictModel):
    id: str = Field(min_length=1)
    system_type: Literal["FRAME", "TRUSS", "WALL", "CORE", "DIAPHRAGM", "OTHER"]
    member_ids: list[str] = Field(default_factory=list)
    surface_ids: list[str] = Field(default_factory=list)
    provenance: Provenance


class Support(StrictModel):
    id: str = Field(min_length=1)
    node_id: str
    restrained_dofs: list[bool] = Field(min_length=6, max_length=6)
    stiffness: list[float | None] | None = Field(default=None, min_length=6, max_length=6)
    provenance: Provenance


class LoadCase(StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: Literal["DEAD", "LIVE", "WIND", "SEISMIC", "THERMAL", "OTHER"]
    provenance: Provenance


class NodalLoad(StrictModel):
    id: str = Field(min_length=1)
    load_case_id: str
    node_id: str
    force_n: list[float] = Field(min_length=3, max_length=3)
    moment_nm: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0], min_length=3, max_length=3)
    provenance: Provenance


class LoadCombination(StrictModel):
    id: str = Field(min_length=1)
    name: str
    factors: dict[str, float]


class ModelAssumption(StrictModel):
    id: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    status: Literal["PROPOSED", "ACCEPTED", "REJECTED", "UNRESOLVED"]
    provenance: Provenance


class Assurance(StrictModel):
    interpretation_status: Literal["INCOMPLETE", "PROPOSED", "REVIEWED"]
    validation_status: Literal["NOT_VALIDATED", "VALIDATED", "INVALID"]
    engineering_approval: Literal["NOT_APPROVED", "APPROVED"]


class StructuralIR(StrictModel):
    ir_schema: Literal["TESSERA-IFC-IR-001"] = "TESSERA-IFC-IR-001"
    ir_version: Literal["0.1.0"] = "0.1.0"
    project: Project
    source: Source
    nodes: list[Node]
    members: list[Member] = Field(default_factory=list)
    surfaces: list[Surface] = Field(default_factory=list)
    connections: list[Connection] = Field(default_factory=list)
    systems: list[StructuralSystem] = Field(default_factory=list)
    materials: list[Material] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    supports: list[Support] = Field(default_factory=list)
    load_cases: list[LoadCase] = Field(default_factory=list)
    nodal_loads: list[NodalLoad] = Field(default_factory=list)
    load_combinations: list[LoadCombination] = Field(default_factory=list)
    assumptions: list[ModelAssumption] = Field(default_factory=list)
    assurance: Assurance

    @model_validator(mode="after")
    def validate_references_and_ids(self):
        collections = {
            "node": self.nodes,
            "member": self.members,
            "surface": self.surfaces,
            "connection": self.connections,
            "system": self.systems,
            "material": self.materials,
            "section": self.sections,
            "support": self.supports,
            "load_case": self.load_cases,
            "nodal_load": self.nodal_loads,
            "load_combination": self.load_combinations,
            "assumption": self.assumptions,
        }
        for label, items in collections.items():
            ids = [item.id for item in items]
            if len(ids) != len(set(ids)):
                raise ValueError(f"Duplicate {label} ID")

        node_ids = {item.id for item in self.nodes}
        member_ids = {item.id for item in self.members}
        surface_ids = {item.id for item in self.surfaces}
        material_ids = {item.id for item in self.materials}
        section_ids = {item.id for item in self.sections}
        load_case_ids = {item.id for item in self.load_cases}

        for member in self.members:
            if member.start_node not in node_ids or member.end_node not in node_ids:
                raise ValueError(f"Member {member.id} references an unknown node")
            if member.section_id not in section_ids:
                raise ValueError(f"Member {member.id} references an unknown section")
            if member.material_id not in material_ids:
                raise ValueError(f"Member {member.id} references an unknown material")
        for surface in self.surfaces:
            if not set(surface.node_ids).issubset(node_ids):
                raise ValueError(f"Surface {surface.id} references an unknown node")
            if surface.material_id not in material_ids:
                raise ValueError(f"Surface {surface.id} references an unknown material")
        for connection in self.connections:
            if connection.node_id not in node_ids or not set(connection.member_ids).issubset(member_ids):
                raise ValueError(f"Connection {connection.id} has unresolved references")
        for system in self.systems:
            if not set(system.member_ids).issubset(member_ids) or not set(system.surface_ids).issubset(surface_ids):
                raise ValueError(f"System {system.id} has unresolved references")
        for support in self.supports:
            if support.node_id not in node_ids:
                raise ValueError(f"Support {support.id} references an unknown node")
        for load in self.nodal_loads:
            if load.node_id not in node_ids or load.load_case_id not in load_case_ids:
                raise ValueError(f"Nodal load {load.id} has unresolved references")
        combination_ids = load_case_ids | {item.id for item in self.load_combinations}
        for combination in self.load_combinations:
            if not set(combination.factors).issubset(combination_ids):
                raise ValueError(f"Load combination {combination.id} references an unknown case/combination")
        return self

    def canonical_json(self) -> str:
        """Stable JSON payload for hashing; excludes presentation-only metadata."""
        payload = self.model_dump(mode="json", by_alias=True, exclude_none=False)
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

    def structural_ir_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    def _all_provenance_items(self) -> list[Provenance]:
        """Collect provenance from every IR collection that carries it."""
        return (
            [item.provenance for item in self.nodes]
            + [item.provenance for item in self.members]
            + [item.provenance for item in self.surfaces]
            + [item.provenance for item in self.connections]
            + [item.provenance for item in self.systems]
            + [item.provenance for item in self.materials]
            + [item.provenance for item in self.sections]
            + [item.provenance for item in self.supports]
            + [item.provenance for item in self.load_cases]
            + [item.provenance for item in self.nodal_loads]
            + [item.provenance for item in self.assumptions]
        )

    def solver_admissibility_issues(self) -> list[str]:
        """Return preflight blockers; this is not a CAL verdict or design check."""
        issues: list[str] = []
        if self.assurance.validation_status != "VALIDATED":
            issues.append("IR_NOT_VALIDATED")
        # Engineer approval is a release gate, not a prerequisite for numerical
        # verification. An IR approval flag is never treated as authenticated.
        if not self.supports:
            issues.append("NO_SUPPORTS_DEFINED")
        if not self.load_cases:
            issues.append("NO_LOAD_CASES_DEFINED")
        if not self.nodal_loads:
            issues.append("NO_NODAL_LOADS_DEFINED")
        if any(item.status == "UNRESOLVED" for item in self.assumptions):
            issues.append("UNRESOLVED_ASSUMPTION")
        provenance_items = self._all_provenance_items()
        if any(item.state == "AI_PROPOSED" for item in provenance_items):
            issues.append("UNREVIEWED_AI_PROPOSAL")
        if any(item.state == "ENGINEER_APPROVED" for item in provenance_items):
            issues.append("UNAUTHENTICATED_ENGINEER_APPROVAL_PROVENANCE")
        return issues

    def release_admissibility_issues(self) -> list[str]:
        """Return release blockers; approval assertions require external authentication."""
        provenance_items = self._all_provenance_items()
        if self.assurance.engineering_approval == "APPROVED" or any(
            item.state == "ENGINEER_APPROVED" for item in provenance_items
        ):
            return ["UNAUTHENTICATED_ENGINEER_APPROVAL_ASSERTION"]
        return ["ENGINEER_APPROVAL_REQUIRED"]
