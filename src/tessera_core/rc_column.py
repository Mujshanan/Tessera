"""Typed geometry inputs for the restricted RC column section workflow.

This module defines geometry only. It deliberately makes no ACI 318 detailing,
strength, reinforcement-ratio, or safety determination.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class LongitudinalBarCoordinate:
    """Centroid of one longitudinal bar, measured from section centre (mm)."""

    x_mm: float
    y_mm: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.x_mm) or not math.isfinite(self.y_mm):
            raise ValueError("RC_BAR_COORDINATES_MUST_BE_FINITE")


@dataclass(frozen=True, slots=True)
class RCColumnDesignInput:
    """Rectangular RC section geometry used by section-response calculations.

    Coordinates use a right-handed section plane with the origin at the
    geometric centre. Width is the x dimension and depth is the y dimension.
    This geometry contract is not a code-compliance check.
    """

    width_mm: float
    depth_mm: float
    longitudinal_bar_diameter_mm: float
    longitudinal_bar_coordinates: tuple[LongitudinalBarCoordinate, ...]

    def __post_init__(self) -> None:
        dimensions = (
            self.width_mm,
            self.depth_mm,
            self.longitudinal_bar_diameter_mm,
        )
        if not all(math.isfinite(value) for value in dimensions):
            raise ValueError("RC_SECTION_DIMENSIONS_MUST_BE_FINITE")
        if self.width_mm <= 0.0 or self.depth_mm <= 0.0:
            raise ValueError("RC_SECTION_DIMENSIONS_MUST_BE_POSITIVE")
        if self.longitudinal_bar_diameter_mm <= 0.0:
            raise ValueError("RC_BAR_DIAMETER_MUST_BE_POSITIVE")
        if self.longitudinal_bar_diameter_mm >= min(self.width_mm, self.depth_mm):
            raise ValueError("RC_BAR_DIAMETER_MUST_BE_SMALLER_THAN_SECTION")

        bars = self.longitudinal_bar_coordinates
        if not isinstance(bars, tuple) or not bars:
            raise ValueError("RC_LONGITUDINAL_BARS_MUST_BE_NONEMPTY_TUPLE")
        if not all(isinstance(bar, LongitudinalBarCoordinate) for bar in bars):
            raise TypeError("RC_BAR_COORDINATES_HAVE_INVALID_TYPE")

        half_width = self.width_mm / 2.0
        half_depth = self.depth_mm / 2.0
        seen: set[tuple[float, float]] = set()
        for bar in bars:
            if abs(bar.x_mm) > half_width or abs(bar.y_mm) > half_depth:
                raise ValueError("RC_BAR_CENTROID_OUTSIDE_SECTION")
            coordinate = (bar.x_mm, bar.y_mm)
            if coordinate in seen:
                raise ValueError("RC_DUPLICATE_BAR_CENTROID")
            seen.add(coordinate)

    @property
    def longitudinal_bar_area_mm2(self) -> float:
        """Area of one circular longitudinal bar."""
        return math.pi * (self.longitudinal_bar_diameter_mm / 2.0) ** 2

    @property
    def total_longitudinal_steel_area_mm2(self) -> float:
        """Sum of longitudinal bar areas for this equal-diameter input model."""
        return len(self.longitudinal_bar_coordinates) * self.longitudinal_bar_area_mm2
