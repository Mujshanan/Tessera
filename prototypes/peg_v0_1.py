# PEG v0.1 — typed dependency graph prototype
# Scope: demonstrate identity, typed relationships, fingerprints and selective invalidation.
# This is a prototype, not yet a production graph store or engineering schema.

from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import networkx as nx

ALLOWED_RELATIONS = {
    "DERIVED_FROM", "DEPENDS_ON", "CONSUMES", "PRODUCES",
    "PARAMETERIZED_BY", "GOVERNED_BY", "DOCUMENTS", "VERIFIED_BY"
}

def stable_fingerprint(payload):
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return sha256(encoded).hexdigest()

@dataclass
class PEGObject:
    object_id: str
    object_type: str
    project_id: str
    revision_id: str
    schema_version: str
    payload: dict
    status: str = "CURRENT"

    @property
    def fingerprint(self):
        return stable_fingerprint({
            "object_id": self.object_id,
            "object_type": self.object_type,
            "project_id": self.project_id,
            "revision_id": self.revision_id,
            "schema_version": self.schema_version,
            "payload": self.payload
        })

class ProjectEngineeringGraph:
    def __init__(self):
        self.graph = nx.DiGraph()
        self.objects = {}

    def add_object(self, obj):
        if obj.object_id in self.objects:
            raise ValueError(f"Duplicate object ID: {obj.object_id}")
        if not all([obj.object_id, obj.object_type, obj.project_id, obj.revision_id, obj.schema_version]):
            raise ValueError("Required identity/version fields missing")
        self.objects[obj.object_id] = obj
        self.graph.add_node(obj.object_id, object_type=obj.object_type, status=obj.status,
                            fingerprint=obj.fingerprint)

    def link(self, source_id, target_id, relation):
        if relation not in ALLOWED_RELATIONS:
            raise ValueError(f"Unsupported relationship type: {relation}")
        if source_id not in self.objects or target_id not in self.objects:
            raise KeyError("Both relationship endpoints must exist")
        self.graph.add_edge(source_id, target_id, relation=relation)

    def invalidate_descendants(self, changed_object_id):
        if changed_object_id not in self.objects:
            raise KeyError(changed_object_id)
        affected = nx.descendants(self.graph, changed_object_id)
        for object_id in affected:
            self.objects[object_id].status = "STALE"
            self.graph.nodes[object_id]["status"] = "STALE"
        return sorted(affected)

    def typed_edges(self):
        return sorted((u, v, data["relation"]) for u, v, data in self.graph.edges(data=True))

# A deliberately small dependency chain:
# source geometry -> parametric member -> analysis task -> analysis result -> design check -> drawing
# A separate schedule depends on an unchanged beam and should remain current.
peg = ProjectEngineeringGraph()
records = [
    PEGObject("SRC-COL-01", "SOURCE_GEOMETRY", "DEMO", "R1", "1", {"width_m": 0.30, "depth_m": 0.30, "height_m": 3.0}),
    PEGObject("PAR-COL-01", "PARAMETRIC_MEMBER", "DEMO", "R1", "1", {"section": "300x300", "storey": "L1"}),
    PEGObject("TASK-ANALYSIS-01", "WORKFLOW_TASK", "DEMO", "R1", "1", {"operation": "linear_static_analysis"}),
    PEGObject("RES-ANALYSIS-01", "ANALYSIS_RESULT", "DEMO", "R1", "1", {"max_displacement_mm": 8.2}),
    PEGObject("CHK-COL-01", "DESIGN_CHECK", "DEMO", "R1", "1", {"utilisation": 0.72}),
    PEGObject("DOC-COL-01", "DRAWING", "DEMO", "R1", "1", {"sheet": "S-101"}),
    PEGObject("SRC-BEAM-01", "SOURCE_GEOMETRY", "DEMO", "R1", "1", {"width_m": 0.25, "depth_m": 0.50, "length_m": 5.0}),
    PEGObject("DOC-BEAM-SCHEDULE", "SCHEDULE", "DEMO", "R1", "1", {"schedule": "beam_schedule"}),
]
for record in records:
    peg.add_object(record)

for source, target, relation in [
    ("SRC-COL-01", "PAR-COL-01", "DERIVED_FROM"),
    ("PAR-COL-01", "TASK-ANALYSIS-01", "CONSUMES"),
    ("TASK-ANALYSIS-01", "RES-ANALYSIS-01", "PRODUCES"),
    ("RES-ANALYSIS-01", "CHK-COL-01", "VERIFIED_BY"),
    ("CHK-COL-01", "DOC-COL-01", "DOCUMENTS"),
    ("SRC-BEAM-01", "DOC-BEAM-SCHEDULE", "DOCUMENTS"),
]:
    peg.link(source, target, relation)

affected = peg.invalidate_descendants("SRC-COL-01")
print("Typed edges:", len(peg.typed_edges()))
print("Invalidated descendants:", affected)
print("Unaffected beam schedule status:", peg.objects["DOC-BEAM-SCHEDULE"].status)
print("Source fingerprint:", peg.objects["SRC-COL-01"].fingerprint)

assert set(affected) == {
    "PAR-COL-01", "TASK-ANALYSIS-01", "RES-ANALYSIS-01", "CHK-COL-01", "DOC-COL-01"
}
assert peg.objects["DOC-BEAM-SCHEDULE"].status == "CURRENT"
assert all(edge[2] in ALLOWED_RELATIONS for edge in peg.typed_edges())
print("PEG prototype checks: PASS")
