"""Solver-independent canonical model for small 2D pin-jointed trusses.

Version 0.1 is deliberately limited to linear-elastic, 2D truss data.
It validates data integrity, not structural stability or design-code compliance.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math


def _finite_number(value: float, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field}: numeric value required")
    if not math.isfinite(value):
        raise ValueError(f"{field}: value must be finite")


def _positive(value: float, field: str) -> None:
    _finite_number(value, field)
    if value <= 0:
        raise ValueError(f"{field}: value must be positive")


def _integer_identifier(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field}: integer identifier required")


def _text_identifier(value: object, field: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field}: string identifier required")
    if not value.strip():
        raise ValueError(f"{field}: identifier must not be blank")


@dataclass(frozen=True)
class Node2D:
    id: int
    x_m: float
    y_m: float


@dataclass(frozen=True)
class TrussMaterial:
    id: str
    youngs_modulus_pa: float


@dataclass(frozen=True)
class TrussSection:
    id: str
    area_m2: float


@dataclass(frozen=True)
class TrussMember:
    id: int
    start_node: int
    end_node: int
    material_id: str
    section_id: str


@dataclass(frozen=True)
class NodalLoad2D:
    node_id: int
    fx_n: float = 0.0
    fy_n: float = 0.0


@dataclass(frozen=True)
class Support2D:
    node_id: int
    restrain_x: bool
    restrain_y: bool


@dataclass(frozen=True)
class TrussModel2D:
    """Immutable SI-unit model contract for a planar pin-jointed truss."""

    model_id: str
    nodes: tuple[Node2D, ...]
    members: tuple[TrussMember, ...]
    materials: tuple[TrussMaterial, ...]
    sections: tuple[TrussSection, ...]
    supports: tuple[Support2D, ...]
    loads: tuple[NodalLoad2D, ...]
    schema_version: str = "0.1"

    def validate(self) -> None:
        _text_identifier(self.model_id, "MODEL_ID")
        _text_identifier(self.schema_version, "SCHEMA_VERSION")
        if self.schema_version != "0.1":
            raise ValueError("SCHEMA_VERSION_UNSUPPORTED")
        if len(self.nodes) < 2 or not self.members:
            raise ValueError("MODEL_INCOMPLETE")

        def unique(items, key, code):
            values = [key(item) for item in items]
            if len(values) != len(set(values)):
                raise ValueError(code)

        expected_types = (
            (self.nodes, Node2D, "NODES"),
            (self.members, TrussMember, "MEMBERS"),
            (self.materials, TrussMaterial, "MATERIALS"),
            (self.sections, TrussSection, "SECTIONS"),
            (self.supports, Support2D, "SUPPORTS"),
            (self.loads, NodalLoad2D, "LOADS"),
        )
        for records, record_type, field in expected_types:
            if not isinstance(records, (tuple, list)):
                raise TypeError(f"{field}_MUST_BE_A_SEQUENCE")
            if any(not isinstance(record, record_type) for record in records):
                raise TypeError(f"{field}_RECORD_TYPE_INVALID")

        for node in self.nodes:
            _integer_identifier(node.id, "NODE_ID")
        for member in self.members:
            _integer_identifier(member.id, "MEMBER_ID")
            _integer_identifier(member.start_node, "MEMBER_START_NODE")
            _integer_identifier(member.end_node, "MEMBER_END_NODE")
            _text_identifier(member.material_id, "MEMBER_MATERIAL_ID")
            _text_identifier(member.section_id, "MEMBER_SECTION_ID")
        for material in self.materials:
            _text_identifier(material.id, "MATERIAL_ID")
        for section in self.sections:
            _text_identifier(section.id, "SECTION_ID")
        for support in self.supports:
            _integer_identifier(support.node_id, "SUPPORT_NODE_ID")
        for load in self.loads:
            _integer_identifier(load.node_id, "LOAD_NODE_ID")

        unique(self.nodes, lambda item: item.id, "NODE_ID_DUPLICATE")
        unique(self.members, lambda item: item.id, "MEMBER_ID_DUPLICATE")
        unique(self.materials, lambda item: item.id, "MATERIAL_ID_DUPLICATE")
        unique(self.sections, lambda item: item.id, "SECTION_ID_DUPLICATE")
        unique(self.supports, lambda item: item.node_id, "SUPPORT_DUPLICATE")

        node_ids = {node.id for node in self.nodes}
        material_ids = {material.id for material in self.materials}
        section_ids = {section.id for section in self.sections}
        for node in self.nodes:
            _finite_number(node.x_m, f"node[{node.id}].x_m")
            _finite_number(node.y_m, f"node[{node.id}].y_m")
        for material in self.materials:
            if not material.id.strip():
                raise ValueError("MATERIAL_ID_REQUIRED")
            _positive(material.youngs_modulus_pa, f"material[{material.id}].E")
        for section in self.sections:
            if not section.id.strip():
                raise ValueError("SECTION_ID_REQUIRED")
            _positive(section.area_m2, f"section[{section.id}].area")

        adjacency = {node_id: set() for node_id in node_ids}
        for member in self.members:
            if member.start_node not in node_ids or member.end_node not in node_ids:
                raise ValueError(f"MEMBER_NODE_UNKNOWN:{member.id}")
            if member.start_node == member.end_node:
                raise ValueError(f"MEMBER_ZERO_SPAN:{member.id}")
            if member.material_id not in material_ids:
                raise ValueError(f"MEMBER_MATERIAL_UNKNOWN:{member.id}")
            if member.section_id not in section_ids:
                raise ValueError(f"MEMBER_SECTION_UNKNOWN:{member.id}")
            start = next(node for node in self.nodes if node.id == member.start_node)
            end = next(node for node in self.nodes if node.id == member.end_node)
            if math.hypot(end.x_m - start.x_m, end.y_m - start.y_m) <= 0.0:
                raise ValueError(f"MEMBER_ZERO_LENGTH:{member.id}")
            adjacency[member.start_node].add(member.end_node)
            adjacency[member.end_node].add(member.start_node)

        reached = {next(iter(node_ids))}
        frontier = list(reached)
        while frontier:
            current = frontier.pop()
            for neighbour in adjacency[current] - reached:
                reached.add(neighbour)
                frontier.append(neighbour)
        if reached != node_ids:
            raise ValueError("MODEL_DISCONNECTED")

        if not self.supports:
            raise ValueError("SUPPORTS_REQUIRED")
        for support in self.supports:
            if support.node_id not in node_ids:
                raise ValueError(f"SUPPORT_NODE_UNKNOWN:{support.node_id}")
            if not isinstance(support.restrain_x, bool) or not isinstance(support.restrain_y, bool):
                raise TypeError("SUPPORT_RESTRAINTS_MUST_BE_BOOLEAN")
            if not support.restrain_x and not support.restrain_y:
                raise ValueError(f"SUPPORT_HAS_NO_RESTRAINT:{support.node_id}")

        if not self.loads:
            raise ValueError("LOADS_REQUIRED")
        for load in self.loads:
            if load.node_id not in node_ids:
                raise ValueError(f"LOAD_NODE_UNKNOWN:{load.node_id}")
            _finite_number(load.fx_n, f"load[{load.node_id}].fx_n")
            _finite_number(load.fy_n, f"load[{load.node_id}].fy_n")

    def to_opensees_truss_adapter_dict(self) -> dict:
        """Convert the supported single-material/single-nodal-load subset.

        The current adapter accepts one vertical downward point load and one
        Young's modulus for the whole model. Other valid canonical models are
        intentionally rejected rather than silently simplified.
        """
        self.validate()
        material_ids = {member.material_id for member in self.members}
        if len(material_ids) != 1:
            raise ValueError("ADAPTER_REQUIRES_SINGLE_MATERIAL")
        if len(self.loads) != 1:
            raise ValueError("ADAPTER_REQUIRES_ONE_NODAL_LOAD")
        load = self.loads[0]
        if not math.isclose(load.fx_n, 0.0, abs_tol=0.0) or load.fy_n >= 0.0:
            raise ValueError("ADAPTER_REQUIRES_DOWNWARD_VERTICAL_LOAD")

        materials = {item.id: item for item in self.materials}
        sections = {item.id: item for item in self.sections}
        material = materials[next(iter(material_ids))]
        return {
            "nodes": {node.id: (node.x_m, node.y_m) for node in self.nodes},
            "members": [
                {
                    "id": member.id,
                    "i": member.start_node,
                    "j": member.end_node,
                    "area": sections[member.section_id].area_m2,
                }
                for member in self.members
            ],
            "E": material.youngs_modulus_pa,
            "supports": {
                support.node_id: (
                    int(support.restrain_x),
                    int(support.restrain_y),
                )
                for support in self.supports
            },
            "load_node": load.node_id,
            "load_N": abs(load.fy_n),
        }

    def fingerprint(self) -> str:
        """Return a deterministic SHA-256 fingerprint of the canonical data."""
        self.validate()
        payload = asdict(self)
        encoded = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        return sha256(encoded).hexdigest()
