"""Typed parameter snapshots and simple parametric geometry.

This module is a consolidated prototype foundation, not a general CAD kernel
or structural design engine.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import math

UNIT_FACTORS = {
    ("length", "m"): 1.0,
    ("length", "mm"): 0.001,
    ("length", "cm"): 0.01,
    ("force", "N"): 1.0,
    ("force", "kN"): 1000.0,
}


def stable_fingerprint(payload):
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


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
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{self.name}: numeric value required")
        if not math.isfinite(value):
            raise ValueError(f"{self.name}: value must be finite")
        if self.minimum is not None and value < self.minimum:
            raise ValueError(f"{self.name}: below minimum {self.minimum} {self.unit}")
        if self.maximum is not None and value > self.maximum:
            raise ValueError(f"{self.name}: above maximum {self.maximum} {self.unit}")
        if self.choices is not None and value not in self.choices:
            raise ValueError(f"{self.name}: value not in allowed choices")
        if (self.dimension, self.unit) not in UNIT_FACTORS:
            raise ValueError(f"{self.name}: unsupported dimension/unit pair")
        return float(value)


@dataclass(frozen=True)
class ParameterSnapshot:
    schema_version: str
    values: tuple

    @property
    def fingerprint(self):
        return stable_fingerprint({
            "schema_version": self.schema_version,
            "values": self.values,
        })


class ParameterRegistry:
    def __init__(self, specs, schema_version="1.0"):
        self.specs = {spec.name: spec for spec in specs}
        self.schema_version = schema_version
        if len(self.specs) != len(specs):
            raise ValueError("Duplicate parameter names")

    def snapshot(self, supplied_values):
        unknown = set(supplied_values) - set(self.specs)
        missing = {
            name for name, spec in self.specs.items()
            if spec.required
        } - set(supplied_values)
        if unknown:
            raise ValueError(f"Unknown parameters: {sorted(unknown)}")
        if missing:
            raise ValueError(f"Missing parameters: {sorted(missing)}")
        normalized = []
        for name, value in supplied_values.items():
            spec = self.specs[name]
            normalized.append((name, spec.validate(value), spec.unit))
        return ParameterSnapshot(self.schema_version, tuple(sorted(normalized)))

    @staticmethod
    def convert(value, dimension, from_unit, to_unit):
        source = UNIT_FACTORS.get((dimension, from_unit))
        target = UNIT_FACTORS.get((dimension, to_unit))
        if source is None or target is None:
            raise ValueError("Unsupported unit or dimension")
        return value * source / target


def regenerate_rectangular_member(snapshot):
    values = {name: value for name, value, _unit in snapshot.values}
    required = {"width_m", "depth_m", "length_m"}
    if set(values) != required:
        raise ValueError(f"Expected exactly {sorted(required)}")
    width, depth, length = (
        values["width_m"], values["depth_m"], values["length_m"]
    )
    if not all(math.isfinite(v) and v > 0 for v in (width, depth, length)):
        raise ValueError("Member dimensions must be positive and finite")
    return {
        "cross_section_area_m2": width * depth,
        "gross_volume_m3": width * depth * length,
        "parameter_snapshot_fingerprint": snapshot.fingerprint,
    }
