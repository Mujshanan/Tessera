# Tessera vertical slice v0.2 — parameter change -> PEG invalidation
# Self-contained integration test. Geometry only; no structural solver or design approval.

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import networkx as nx

def fp(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

@dataclass
class Node:
    node_id: str
    kind: str
    payload: dict
    status: str = "CURRENT"
    fingerprint: str = ""

class IntegratedPEG:
    def __init__(self):
        self.g = nx.DiGraph()
        self.nodes = {}
    def add(self, node):
        if node.node_id in self.nodes: raise ValueError("duplicate node")
        node.fingerprint = fp({"id":node.node_id,"kind":node.kind,"payload":node.payload})
        self.nodes[node.node_id] = node
        self.g.add_node(node.node_id)
    def link(self, upstream, downstream):
        if upstream not in self.nodes or downstream not in self.nodes: raise KeyError("unknown endpoint")
        self.g.add_edge(upstream, downstream)
    def revise_payload(self, node_id, payload):
        node = self.nodes[node_id]
        new_fp = fp({"id":node.node_id,"kind":node.kind,"payload":payload})
        if new_fp == node.fingerprint: return []
        node.payload = payload
        node.fingerprint = new_fp
        affected = sorted(nx.descendants(self.g, node_id))
        for key in affected: self.nodes[key].status = "STALE"
        return affected

# Parameter contract: canonical SI units, finite positive dimensions, explicit bounds.
PARAMETER_BOUNDS = {
    "width_m": (0.05, 2.0),
    "depth_m": (0.05, 2.0),
    "length_m": (0.1, 30.0),
}
def validate_parameters(values):
    if set(values) != set(PARAMETER_BOUNDS): raise ValueError("missing or unknown parameter")
    clean = {}
    for key, (lo, hi) in PARAMETER_BOUNDS.items():
        value = values[key]
        if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value):
            raise ValueError(f"{key}: finite numeric value required")
        if not lo <= value <= hi: raise ValueError(f"{key}: outside permitted range")
        clean[key] = float(value)
    return clean

def member_geometry(values):
    p = validate_parameters(values)
    return {"area_m2":p["width_m"]*p["depth_m"],
            "gross_volume_m3":p["width_m"]*p["depth_m"]*p["length_m"],
            "parameter_fingerprint":fp(p)}

peg2 = IntegratedPEG()
peg2.add(Node("PARAM-COL-01","PARAMETER_SET",validate_parameters({"width_m":0.30,"depth_m":0.30,"length_m":3.0})))
peg2.add(Node("GEOM-COL-01","GENERATED_GEOMETRY",member_geometry(peg2.nodes["PARAM-COL-01"].payload)))
peg2.add(Node("TASK-ANALYSIS-01","WORKFLOW_TASK",{"solver":"structural_solver_adapter","state":"NOT_EXECUTED"}))
peg2.add(Node("RESULT-ANALYSIS-01","ANALYSIS_RESULT",{"state":"NOT_AVAILABLE"}))
peg2.add(Node("CHECK-COL-01","DESIGN_CHECK",{"state":"NOT_AVAILABLE"}))
peg2.add(Node("DOC-COL-01","DOCUMENT",{"state":"NOT_GENERATED"}))
peg2.add(Node("BEAM-SCHEDULE-01","DOCUMENT",{"member":"unrelated beam"}))
for a,b in [("PARAM-COL-01","GEOM-COL-01"),("GEOM-COL-01","TASK-ANALYSIS-01"),
            ("TASK-ANALYSIS-01","RESULT-ANALYSIS-01"),("RESULT-ANALYSIS-01","CHECK-COL-01"),
            ("CHECK-COL-01","DOC-COL-01")]:
    peg2.link(a,b)

old_param_fp = peg2.nodes["PARAM-COL-01"].fingerprint
old_geom = peg2.nodes["GEOM-COL-01"].payload
new_params = validate_parameters({"width_m":0.35,"depth_m":0.30,"length_m":3.0})
new_geom = member_geometry(new_params)
assert new_params != peg2.nodes["PARAM-COL-01"].payload
affected = peg2.revise_payload("PARAM-COL-01",new_params)
peg2.nodes["GEOM-COL-01"].payload = new_geom
peg2.nodes["GEOM-COL-01"].fingerprint = fp({"id":"GEOM-COL-01","kind":"GENERATED_GEOMETRY","payload":new_geom})

# Regression checks for the integrated contract.
assert old_param_fp != peg2.nodes["PARAM-COL-01"].fingerprint
assert old_geom["gross_volume_m3"] == 0.27
assert abs(new_geom["gross_volume_m3"] - 0.315) < 1e-12
assert set(affected) == {"GEOM-COL-01","TASK-ANALYSIS-01","RESULT-ANALYSIS-01","CHECK-COL-01","DOC-COL-01"}
assert peg2.nodes["BEAM-SCHEDULE-01"].status == "CURRENT"
assert all(peg2.nodes[k].status == "STALE" for k in affected)
assert peg2.nodes["PARAM-COL-01"].status == "CURRENT"

# Fail-closed parameter cases.
for bad in [
    {"width_m":0.0,"depth_m":0.3,"length_m":3.0},
    {"width_m":float("nan"),"depth_m":0.3,"length_m":3.0},
    {"width_m":0.3,"depth_m":0.3},
    {"width_m":3.0,"depth_m":0.3,"length_m":3.0},
]:
    try: validate_parameters(bad)
    except (ValueError, TypeError): pass
    else: raise AssertionError(f"Invalid parameters accepted: {bad}")

print("PARAMETER CHANGE -> PEG INVALIDATION: PASS")
print("Old/new volume (m3):", old_geom["gross_volume_m3"], "->", new_geom["gross_volume_m3"])
print("Invalidated:", affected)
print("Unrelated beam schedule:", peg2.nodes["BEAM-SCHEDULE-01"].status)
print("Parameter validation negative cases: PASS")
print("LIMITATION: downstream solver/check/document nodes are invalidated only; no solver or design check executed.")
