"""Independent reference implementation for parameterized RC section resultants.

This verifier intentionally imports neither the production ACI section module
nor its polygon helpers. It independently clips the section polygon, computes
its area/centroid, and assembles steel and displaced-concrete forces.
"""
from __future__ import annotations

import math
from typing import Any


def _clip_half_plane(
    vertices: list[tuple[float, float]],
    normal: tuple[float, float],
    limit: float,
) -> list[tuple[float, float]]:
    if not vertices:
        return []
    nx, ny = normal
    output: list[tuple[float, float]] = []
    for index, start in enumerate(vertices):
        end = vertices[(index + 1) % len(vertices)]
        fs = nx * start[0] + ny * start[1] - limit
        fe = nx * end[0] + ny * end[1] - limit
        start_in = fs >= -1e-10
        end_in = fe >= -1e-10
        if start_in and end_in:
            output.append(end)
        elif start_in and not end_in:
            ratio = fs / (fs - fe)
            output.append((
                start[0] + ratio * (end[0] - start[0]),
                start[1] + ratio * (end[1] - start[1]),
            ))
        elif not start_in and end_in:
            ratio = fs / (fs - fe)
            output.append((
                start[0] + ratio * (end[0] - start[0]),
                start[1] + ratio * (end[1] - start[1]),
            ))
            output.append(end)
    return output


def _area_centroid(vertices: list[tuple[float, float]]) -> tuple[float, float, float]:
    if len(vertices) < 3:
        return 0.0, 0.0, 0.0
    cross_terms = []
    for i, point in enumerate(vertices):
        nxt = vertices[(i + 1) % len(vertices)]
        cross_terms.append(point[0] * nxt[1] - nxt[0] * point[1])
    twice_area = sum(cross_terms)
    if abs(twice_area) < 1e-16:
        return 0.0, 0.0, 0.0
    x_moment = sum(
        (vertices[i][0] + vertices[(i + 1) % len(vertices)][0]) * cross_terms[i]
        for i in range(len(vertices))
    )
    y_moment = sum(
        (vertices[i][1] + vertices[(i + 1) % len(vertices)][1]) * cross_terms[i]
        for i in range(len(vertices))
    )
    return (
        abs(twice_area) / 2.0,
        x_moment / (3.0 * twice_area),
        y_moment / (3.0 * twice_area),
    )


def independently_evaluate_aci_nominal_section(
    design: Any,
    *,
    alpha1: float,
    beta1: float,
    epsilon_cu: float,
    steel_modulus_mpa: float,
    neutral_axis_depth_mm: float,
    compression_angle_rad: float,
) -> dict[str, float]:
    """Independent Pn/Mnx/Mny resultants using explicit supplied parameters."""
    values = (
        alpha1, beta1, epsilon_cu, steel_modulus_mpa,
        neutral_axis_depth_mm, compression_angle_rad,
    )
    if not all(math.isfinite(v) for v in values):
        raise ValueError("VERIFY_NONFINITE_PARAMETER")
    if not (0 < alpha1 <= 1 and 0 < beta1 <= 1):
        raise ValueError("VERIFY_STRESS_BLOCK_PARAMETER_OUT_OF_RANGE")
    if min(epsilon_cu, steel_modulus_mpa, neutral_axis_depth_mm) <= 0:
        raise ValueError("VERIFY_NONPOSITIVE_SECTION_PARAMETER")

    ux = math.cos(compression_angle_rad)
    uy = math.sin(compression_angle_rad)
    magnitude = math.hypot(ux, uy)
    ux, uy = ux / magnitude, uy / magnitude
    corners = [
        (-design.width_mm / 2, -design.depth_mm / 2),
        ( design.width_mm / 2, -design.depth_mm / 2),
        ( design.width_mm / 2,  design.depth_mm / 2),
        (-design.width_mm / 2,  design.depth_mm / 2),
    ]
    extreme_projection = max(ux * x + uy * y for x, y in corners)
    cutoff = extreme_projection - beta1 * neutral_axis_depth_mm
    compressed_polygon = _clip_half_plane(corners, (ux, uy), cutoff)
    concrete_area, centroid_x, centroid_y = _area_centroid(compressed_polygon)

    sigma_c = alpha1 * design.concrete_specified_compressive_strength_mpa
    pc = sigma_c * concrete_area
    mcx = pc * centroid_y
    mcy = -pc * centroid_x

    as_bar = math.pi * design.longitudinal_bar_diameter_mm**2 / 4.0
    ps = msx = msy = 0.0
    bar_strains = []
    for item in design.longitudinal_bar_coordinates:
        projection = ux * item.x_mm + uy * item.y_mm
        depth = extreme_projection - projection
        eps = epsilon_cu * (1.0 - depth / neutral_axis_depth_mm)
        bar_strains.append(eps)
        sigma_s = max(
            -design.reinforcement_specified_yield_strength_mpa,
            min(design.reinforcement_specified_yield_strength_mpa,
                steel_modulus_mpa * eps),
        )
        force = sigma_s * as_bar
        ps += force
        msx += force * item.y_mm
        msy -= force * item.x_mm
        if projection >= cutoff - 1e-10:
            removed = sigma_c * as_bar
            pc -= removed
            mcx -= removed * item.y_mm
            mcy += removed * item.x_mm

    return {
        "pn_kN": (pc + ps) / 1000.0,
        "mnx_kNm": (mcx + msx) / 1_000_000.0,
        "mny_kNm": (mcy + msy) / 1_000_000.0,
        "concrete_pn_kN": pc / 1000.0,
        "steel_pn_kN": ps / 1000.0,
        "compression_block_area_mm2": concrete_area,
        "compression_block_centroid_x_mm": centroid_x,
        "compression_block_centroid_y_mm": centroid_y,
        "maximum_steel_strain": max(bar_strains),
        "minimum_steel_strain": min(bar_strains),
        "maximum_tensile_steel_strain": max(0.0, -min(bar_strains)),
    }


def compare_aci_nominal_section(
    production: Any,
    independent: dict[str, float],
    *,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-9,
) -> dict[str, float | bool]:
    fields = (
        "pn_kN", "mnx_kNm", "mny_kNm", "concrete_pn_kN",
        "steel_pn_kN", "compression_block_area_mm2",
        "compression_block_centroid_x_mm",
        "compression_block_centroid_y_mm",
        "maximum_steel_strain", "minimum_steel_strain",
        "maximum_tensile_steel_strain",
    )
    result: dict[str, float | bool] = {"passed": True}
    for name in fields:
        actual = float(getattr(production, name))
        reference = float(independent[name])
        difference = abs(actual - reference)
        allowance = absolute_tolerance + relative_tolerance * max(
            abs(actual), abs(reference)
        )
        result[name + "_absolute_error"] = difference
        if difference > allowance:
            result["passed"] = False
    return result



def independently_sample_nominal_interaction_cloud(
    design: Any,
    *,
    alpha1: float,
    beta1: float,
    epsilon_cu: float,
    steel_modulus_mpa: float,
    neutral_axis_depths_mm: tuple[float, ...],
    compression_angles_rad: tuple[float, ...],
) -> list[dict[str, float]]:
    """Independently sample the caller's depth-angle Cartesian product."""
    if not neutral_axis_depths_mm or not compression_angles_rad:
        raise ValueError("VERIFY_EMPTY_INTERACTION_GRID")
    if len(neutral_axis_depths_mm) * len(compression_angles_rad) > 10000:
        raise ValueError("VERIFY_INTERACTION_GRID_TOO_LARGE")
    if len(set(neutral_axis_depths_mm)) != len(neutral_axis_depths_mm):
        raise ValueError("VERIFY_DUPLICATE_INTERACTION_DEPTH")
    if len(set(compression_angles_rad)) != len(compression_angles_rad):
        raise ValueError("VERIFY_DUPLICATE_INTERACTION_ANGLE")

    sampled: list[dict[str, float]] = []
    for depth in neutral_axis_depths_mm:
        for angle in compression_angles_rad:
            row = independently_evaluate_aci_nominal_section(
                design,
                alpha1=alpha1,
                beta1=beta1,
                epsilon_cu=epsilon_cu,
                steel_modulus_mpa=steel_modulus_mpa,
                neutral_axis_depth_mm=depth,
                compression_angle_rad=angle,
            )
            row["neutral_axis_depth_mm"] = depth
            row["compression_angle_rad"] = angle
            sampled.append(row)
    return sampled
