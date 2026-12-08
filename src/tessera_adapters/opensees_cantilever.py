"""Small OpenSeesPy adapter benchmark: 2D elastic cantilever.

This is a verification fixture, not a general-purpose structural solver adapter.
Units: SI (m, N, Pa).
"""
from __future__ import annotations
import hashlib
import json
import sys
from typing import Any

import openseespy.opensees as ops


def fingerprint(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def run_cantilever(*, E_pa: float, I_m4: float, A_m2: float,
                   length_m: float, tip_load_n: float, n_elements: int = 2) -> dict:
    values = (E_pa, I_m4, A_m2, length_m, tip_load_n)
    if not all(isinstance(v, (int, float)) and v > 0 for v in values):
        raise ValueError("E, I, A, length and downward load must be positive finite numbers")
    if not all(v < float("inf") for v in values):
        raise ValueError("Inputs must be finite")
    if not isinstance(n_elements, int) or n_elements < 1:
        raise ValueError("n_elements must be a positive integer")

    model = {
        "benchmark": "2D Euler-Bernoulli cantilever with tip point load",
        "E_Pa": float(E_pa), "I_m4": float(I_m4), "A_m2": float(A_m2),
        "length_m": float(length_m), "tip_load_N_downward": float(tip_load_n),
        "n_elements": n_elements,
    }
    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        for i in range(n_elements + 1):
            ops.node(i + 1, length_m * i / n_elements, 0.0)
        ops.fix(1, 1, 1, 1)
        ops.geomTransf("Linear", 1)
        for i in range(n_elements):
            ops.element("elasticBeamColumn", i + 1, i + 1, i + 2,
                        A_m2, E_pa, I_m4, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        ops.load(n_elements + 1, 0.0, -tip_load_n, 0.0)
        ops.constraints("Plain")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 20)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        status = ops.analyze(1)
        if status != 0:
            raise RuntimeError(f"OpenSees analysis failed with status {status}")
        ops.reactions()
        output = {
            "tip_vertical_m": float(ops.nodeDisp(n_elements + 1, 2)),
            "tip_rotation_rad": float(ops.nodeDisp(n_elements + 1, 3)),
            "support_vertical_N": float(ops.nodeReaction(1, 2)),
            "analysis_status": int(status),
        }
        return {
            "model": model,
            "model_fingerprint": fingerprint(model),
            "software": {"python": sys.version.split()[0], "openseespy": "3.8.0.0"},
            "output": output,
            "output_fingerprint": fingerprint(output),
        }
    finally:
        ops.wipe()
