"""Node catalog, graph layout, and live Python source inspection for Tessera UI."""
from __future__ import annotations

from hashlib import sha256
import inspect
from pathlib import Path

from tessera_adapters.opensees_truss import direct_stiffness, run_opensees
from tessera_core.assurance import create_evidence_record, verify_structural_results
from tessera_core.production import (
    TrussProductionWorkflow,
    build_truss_model,
    calculate_steel_quantities,
    make_truss_snapshot,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_CUSTOM_MODEL_CODE = '''"""Editable parametric 2D truss generator (sandboxed).

Modify geometry or add members/nodes (keep node 3 as the loaded apex node)
and click "Commit & Run" to invalidate downstream OpenSeesPy + CAL checks.
"""
import math


def build_model(inputs: dict) -> dict:
    span = float(inputs["span_m"])
    rise = float(inputs["rise_m"])
    area = float(inputs["area_m2"])
    E = float(inputs["elastic_modulus_pa"])

    # Classic 3-member truss (or try uncommenting the 5-member king-post below!)
    return {
        "nodes": {
            1: (0.0, 0.0),
            2: (span, 0.0),
            3: (span / 2.0, rise),
        },
        "members": [
            {"id": 1, "i": 1, "j": 2, "area": area, "role": "BOTTOM_CHORD"},
            {"id": 2, "i": 1, "j": 3, "area": area, "role": "LEFT_DIAGONAL"},
            {"id": 3, "i": 2, "j": 3, "area": area, "role": "RIGHT_DIAGONAL"},
        ],
        "E": E,
        "supports": {1: (1, 1), 2: (0, 1)},
        "load_node": 3,
    }
'''

NODE_SPECS = [
    {
        "id": "STRUCTURE_INPUT",
        "label": "Structure Parameters",
        "subtitle": "span_m, rise_m, area_m2, E, density",
        "category": "input",
        "position": {"x": 40, "y": 60},
        "target": make_truss_snapshot,
    },
    {
        "id": "LOAD_INPUT",
        "label": "Load Case 01",
        "subtitle": "Vertical apex load (N)",
        "category": "input",
        "position": {"x": 40, "y": 350},
        "target": TrussProductionWorkflow._validated_load_input,
    },
    {
        "id": "MODEL",
        "label": "Parametric Truss Model",
        "subtitle": "Canonical 2D truss topology",
        "category": "geometry",
        "position": {"x": 380, "y": 60},
        "target": build_truss_model,
        "forkable": True,
    },
    {
        "id": "CAL_ADMISSION",
        "label": "CAL Admission Gate",
        "subtitle": "Pre-dispatch authorization & digest lock",
        "category": "assurance",
        "position": {"x": 380, "y": 330},
        "target": TrussProductionWorkflow._admit_and_gate,
    },
    {
        "id": "SOLVER",
        "label": "OpenSeesPy Solver",
        "subtitle": "openseespy 3.8.0.0 elastic truss",
        "category": "solver",
        "position": {"x": 700, "y": 40},
        "target": run_opensees,
    },
    {
        "id": "REFERENCE",
        "label": "Direct Stiffness Ref",
        "subtitle": "Independent NumPy solver",
        "category": "solver",
        "position": {"x": 700, "y": 200},
        "target": direct_stiffness,
    },
    {
        "id": "QUANTITIES",
        "label": "Steel Quantities",
        "subtitle": "Gross prismatic volume & mass",
        "category": "quantity",
        "position": {"x": 700, "y": 360},
        "target": calculate_steel_quantities,
    },
    {
        "id": "CAL",
        "label": "CAL Verification",
        "subtitle": "Solver vs. reference reconciliation",
        "category": "assurance",
        "position": {"x": 1020, "y": 140},
        "target": verify_structural_results,
    },
    {
        "id": "EVIDENCE",
        "label": "Evidence Ledger",
        "subtitle": "Revision-bound SHA-256 record",
        "category": "assurance",
        "position": {"x": 1310, "y": 210},
        "target": create_evidence_record,
    },
    {
        "id": "REPORT",
        "label": "Engineering Report",
        "subtitle": "AWAITING_ENGINEER release package",
        "category": "output",
        "position": {"x": 1600, "y": 210},
        "target": TrussProductionWorkflow._make_report,
    },
]

EDGES = [
    ("STRUCTURE_INPUT", "MODEL"),
    ("STRUCTURE_INPUT", "QUANTITIES"),
    ("MODEL", "CAL_ADMISSION"),
    ("LOAD_INPUT", "CAL_ADMISSION"),
    ("CAL_ADMISSION", "SOLVER"),
    ("CAL_ADMISSION", "REFERENCE"),
    ("MODEL", "SOLVER"),
    ("LOAD_INPUT", "SOLVER"),
    ("MODEL", "REFERENCE"),
    ("LOAD_INPUT", "REFERENCE"),
    ("MODEL", "QUANTITIES"),
    ("CAL_ADMISSION", "CAL"),
    ("MODEL", "CAL"),
    ("SOLVER", "CAL"),
    ("REFERENCE", "CAL"),
    ("CAL", "EVIDENCE"),
    ("QUANTITIES", "EVIDENCE"),
    ("EVIDENCE", "REPORT"),
    ("CAL", "REPORT"),
    ("QUANTITIES", "REPORT"),
]


def inspect_core_node_source(node_id: str) -> dict:
    """Return live Python source, file location, and SHA-256 for a core node."""
    spec = next((item for item in NODE_SPECS if item["id"] == node_id), None)
    if spec is None:
        raise KeyError(f"Unknown node ID: {node_id}")
    fn = spec["target"]
    source = inspect.getsource(fn)
    src_file = inspect.getsourcefile(fn)
    _, start_line = inspect.getsourcelines(fn)
    rel_path = src_file or ""
    if src_file:
        try:
            rel_path = Path(src_file).resolve().relative_to(REPO_ROOT).as_posix()
        except ValueError:
            rel_path = str(src_file)
    return {
        "node_id": node_id,
        "label": spec["label"],
        "provenance": "CORE_VERIFIED",
        "editable": False,
        "forkable": bool(spec.get("forkable", False)),
        "module": fn.__module__,
        "symbol": fn.__qualname__,
        "file_path": rel_path,
        "start_line": start_line,
        "source": source,
        "code_sha256": sha256(source.encode("utf-8")).hexdigest(),
    }
