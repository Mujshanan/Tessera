# Tessera — Parametric Engine Prototype v0.1
# Purpose: typed parameters, units, bounds, immutable parameter snapshots and deterministic regeneration.
# This is a software contract prototype, not a structural design/checking engine.

from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType
import json

UNIT_FACTORS = {
    ("length", "m"): 1.0,
    ("length", "mm"): 0.001,
    ("length", "cm"): 0.01,
    ("force", "N"): 1.0,
    ("force", "kN"): 1000.0,
}

@dataclass(frozen=True)
class ParameterSpec:
    name: str
    dimension: str
    unit: str
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple | None = None
    required: bool = True

    def validate(self, value):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise TypeError(f"{self.name}: numeric value required")
        if self.minimum is not None and value < self.minimum:
            raise ValueError(f"{self.name}: below minimum {self.minimum} {self.unit}")
        if self.maximum is not None and value > self.maximum:
            raise ValueError(f"{self.name}: above maximum {self.maximum} {self.unit}")
        if self.choices is not None and value not in self.choices:
            raise ValueError(f"{self.name}: value not in allowed choices")
        return float(value)

@dataclass(frozen=True)
class ParameterSnapshot:
    schema_version: str
    values: tuple  # sorted (name, value, unit) tuples

    @property
    def fingerprint(self):
        payload = {"schema_version": self.schema_version, "values": self.values}
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return sha256(raw).hexdigest()

class ParameterRegistry:
    def __init__(self, specs, schema_version="1.0"):
        self.specs = {s.name: s for s in specs}
        self.schema_version = schema_version
        if len(self.specs) != len(specs):
            raise ValueError("Duplicate parameter names")

    def snapshot(self, supplied_values):
        unknown = set(supplied_values) - set(self.specs)
        missing = {n for n, s in self.specs.items() if s.required} - set(supplied_values)
        if unknown:
            raise ValueError(f"Unknown parameters: {sorted(unknown)}")
        if missing:
            raise ValueError(f"Missing parameters: {sorted(missing)}")
        normalized = []
        for name, value in supplied_values.items():
            spec = self.specs[name]
            normalized.append((name, spec.validate(value), spec.unit))
        return ParameterSnapshot(self.schema_version, tuple(sorted(normalized)))

    def convert(self, value, dimension, from_unit, to_unit):
        source = UNIT_FACTORS.get((dimension, from_unit))
        target = UNIT_FACTORS.get((dimension, to_unit))
        if source is None or target is None:
            raise ValueError("Unsupported unit or dimension")
        return value * source / target

def regenerate_rectangular_member(snapshot):
    values = {name: value for name, value, unit in snapshot.values}
    b = values["width_m"]
    h = values["depth_m"]
    L = values["length_m"]
    if min(b, h, L) <= 0:
        raise ValueError("Member dimensions must be positive")
    # Geometric properties only; not a structural capacity or code check.
    return {
        "cross_section_area_m2": b * h,
        "gross_volume_m3": b * h * L,
        "geometry_fingerprint": snapshot.fingerprint,
        "parameter_snapshot_fingerprint": snapshot.fingerprint,
    }

specs = [
    ParameterSpec("width_m", "length", "m", minimum=0.05, maximum=2.0),
    ParameterSpec("depth_m", "length", "m", minimum=0.05, maximum=2.0),
    ParameterSpec("length_m", "length", "m", minimum=0.1, maximum=30.0),
]
registry = ParameterRegistry(specs)

revision_a = registry.snapshot({"width_m": 0.30, "depth_m": 0.30, "length_m": 3.0})
revision_b = registry.snapshot({"width_m": 0.35, "depth_m": 0.30, "length_m": 3.0})
geometry_a = regenerate_rectangular_member(revision_a)
geometry_b = regenerate_rectangular_member(revision_b)

assert revision_a.fingerprint != revision_b.fingerprint
assert geometry_a["gross_volume_m3"] == 0.27
assert abs(geometry_b["gross_volume_m3"] - 0.315) < 1e-12
assert registry.convert(300, "length", "mm", "m") == 0.3

try:
    registry.snapshot({"width_m": 3.0, "depth_m": 0.30, "length_m": 3.0})
    raise AssertionError("Out-of-range parameter was accepted")
except ValueError:
    pass

try:
    registry.snapshot({"width_m": 0.30, "depth_m": 0.30, "length_m": 3.0, "unexpected": 1})
    raise AssertionError("Unknown parameter was accepted")
except ValueError:
    pass

print("Revision A fingerprint:", revision_a.fingerprint)
print("Revision B fingerprint:", revision_b.fingerprint)
print("Revision A gross volume (m3):", geometry_a["gross_volume_m3"])
print("Revision B gross volume (m3):", geometry_b["gross_volume_m3"])
print("Unit conversion 300 mm -> m:", registry.convert(300, "length", "mm", "m"))
print("Parameter validation and regeneration checks: PASS")
print("LIMITATION: geometry-only demonstration; no solver, design capacity or code compliance.")
