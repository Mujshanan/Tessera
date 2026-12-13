"""Limited ANSI/AISC 360-22 axial-member checks for 2D truss sizing.

Scope: Chapter D tension and Chapter E flexural buckling of compression
members, for sections whose local elements have independently been confirmed
non-slender. This module does not check connections, combined forces, flexure,
shear, torsion, system stability, or serviceability.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal, Sequence

DesignMethod = Literal["LRFD", "ASD"]


def _positive_finite(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name}_MUST_BE_NUMERIC")
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name}_MUST_BE_POSITIVE_FINITE")


@dataclass(frozen=True)
class SteelMaterial:
    """Isotropic structural steel properties, SI units."""
    designation: str
    fy_pa: float
    fu_pa: float | None = None
    elastic_modulus_pa: float = 200.0e9

    def validate(self) -> None:
        if not isinstance(self.designation, str) or not self.designation.strip():
            raise ValueError("MATERIAL_DESIGNATION_REQUIRED")
        _positive_finite(self.fy_pa, "FY")
        if self.fu_pa is not None:
            _positive_finite(self.fu_pa, "FU")
            if self.fu_pa < self.fy_pa:
                raise ValueError("FU_MUST_NOT_BE_LESS_THAN_FY")
        _positive_finite(self.elastic_modulus_pa, "ELASTIC_MODULUS")


@dataclass(frozen=True)
class SteelSection:
    """Section data; dimensions/properties must come from a traceable source.

    effective_net_area_m2 is connection-dependent (An reduced by applicable
    shear-lag effects). It is deliberately not inferred from gross area.
    """
    designation: str
    gross_area_m2: float
    minimum_radius_of_gyration_m: float
    effective_net_area_m2: float | None = None

    def validate(self) -> None:
        if not isinstance(self.designation, str) or not self.designation.strip():
            raise ValueError("SECTION_DESIGNATION_REQUIRED")
        _positive_finite(self.gross_area_m2, "GROSS_AREA")
        _positive_finite(self.minimum_radius_of_gyration_m, "MINIMUM_RADIUS")
        if self.effective_net_area_m2 is not None:
            _positive_finite(self.effective_net_area_m2, "EFFECTIVE_NET_AREA")
            if self.effective_net_area_m2 > self.gross_area_m2:
                raise ValueError("EFFECTIVE_NET_AREA_EXCEEDS_GROSS_AREA")


@dataclass(frozen=True)
class AxialMemberCheck:
    member_id: str
    section: str
    method: DesignMethod
    force_n: float
    limit_state: str
    nominal_strength_n: float
    available_strength_n: float
    demand_capacity_ratio: float
    passes: bool
    calculation: dict[str, float | str]


def check_axial_member(
    *,
    member_id: str,
    section: SteelSection,
    material: SteelMaterial,
    axial_force_n: float,
    method: DesignMethod,
    effective_length_m: float | None = None,
    effective_net_area_m2: float | None = None,
    local_elements_confirmed_non_slender: bool = False,
) -> AxialMemberCheck:
    """Check a single axial member under AISC 360-22 Chapters D or E.

    Positive axial force is tension; negative is compression. For tension,
    effective net area Ae must be explicitly supplied either in the section
    or as an override. For compression, KL and r_min are used with E3;
    local_elements_confirmed_non_slender must be true because Chapter E local
    slender-element reductions are not implemented in this initial version.
    """
    if not isinstance(member_id, str) or not member_id.strip():
        raise ValueError("MEMBER_ID_REQUIRED")
    section.validate()
    material.validate()
    if method not in ("LRFD", "ASD"):
        raise ValueError("DESIGN_METHOD_MUST_BE_LRFD_OR_ASD")
    if isinstance(axial_force_n, bool) or not isinstance(axial_force_n, (int, float)):
        raise TypeError("AXIAL_FORCE_MUST_BE_NUMERIC")
    if not math.isfinite(axial_force_n):
        raise ValueError("AXIAL_FORCE_MUST_BE_FINITE")
    if axial_force_n == 0.0:
        return AxialMemberCheck(
            member_id, section.designation, method, 0.0, "ZERO_DEMAND",
            0.0, math.inf, 0.0, True, {"demand_n": 0.0},
        )

    demand = abs(float(axial_force_n))
    area = section.gross_area_m2
    if axial_force_n > 0.0:
        ae = effective_net_area_m2
        if ae is None:
            ae = section.effective_net_area_m2
        if ae is None:
            raise ValueError("TENSION_REQUIRES_EXPLICIT_EFFECTIVE_NET_AREA")
        _positive_finite(ae, "EFFECTIVE_NET_AREA")
        if ae > area:
            raise ValueError("EFFECTIVE_NET_AREA_EXCEEDS_GROSS_AREA")

        if material.fu_pa is None:
            raise ValueError("TENSION_REQUIRES_ULTIMATE_STRENGTH_FU")
        pn_yield = material.fy_pa * area
        pn_rupture = material.fu_pa * ae
        if method == "LRFD":
            available_yield = 0.90 * pn_yield
            available_rupture = 0.75 * pn_rupture
        else:
            available_yield = pn_yield / 1.67
            available_rupture = pn_rupture / 2.00
        available = min(available_yield, available_rupture)
        governing = "GROSS_SECTION_YIELDING" if available_yield <= available_rupture else "NET_SECTION_RUPTURE"
        nominal = pn_yield if governing == "GROSS_SECTION_YIELDING" else pn_rupture
        factors = {
            "phi_yield": 0.90, "omega_yield": 1.67,
            "phi_rupture": 0.75, "omega_rupture": 2.00,
        }
        calc = {
            "gross_area_m2": area, "effective_net_area_m2": ae,
            "fy_pa": material.fy_pa, "fu_pa": material.fu_pa,
            "nominal_yield_n": pn_yield, "nominal_rupture_n": pn_rupture,
            "available_yield_n": available_yield,
            "available_rupture_n": available_rupture,
            **factors,
        }
        limit_state = governing
    else:
        if not local_elements_confirmed_non_slender:
            raise ValueError("COMPRESSION_REQUIRES_NONSLENDER_LOCAL_ELEMENT_CONFIRMATION")
        if effective_length_m is None:
            raise ValueError("COMPRESSION_REQUIRES_EFFECTIVE_LENGTH")
        _positive_finite(effective_length_m, "EFFECTIVE_LENGTH")
        slenderness = effective_length_m / section.minimum_radius_of_gyration_m
        if not math.isfinite(slenderness) or slenderness <= 0.0:
            raise ValueError("SLENDERNESS_INVALID")
        fe = (math.pi**2 * material.elastic_modulus_pa) / (slenderness**2)
        ratio = material.fy_pa / fe
        if ratio <= 2.25:
            fcr = (0.658**ratio) * material.fy_pa
        else:
            fcr = 0.877 * fe
        pn = fcr * area
        available = 0.90 * pn if method == "LRFD" else pn / 1.67
        nominal = pn
        limit_state = "FLEXURAL_BUCKLING_E3"
        calc = {
            "gross_area_m2": area,
            "minimum_radius_of_gyration_m": section.minimum_radius_of_gyration_m,
            "effective_length_m": effective_length_m,
            "slenderness_KL_over_r": slenderness,
            "elastic_buckling_stress_fe_pa": fe,
            "fy_over_fe": ratio,
            "critical_stress_fcr_pa": fcr,
            "nominal_compressive_strength_n": pn,
            "phi_c": 0.90, "omega_c": 1.67,
        }

    ratio_dc = demand / available
    return AxialMemberCheck(
        member_id=member_id,
        section=section.designation,
        method=method,
        force_n=float(axial_force_n),
        limit_state=limit_state,
        nominal_strength_n=float(nominal),
        available_strength_n=float(available),
        demand_capacity_ratio=float(ratio_dc),
        passes=bool(ratio_dc <= 1.0),
        calculation=calc,
    )


@dataclass(frozen=True)
class SectionSelection:
    selected: SteelSection | None
    check: AxialMemberCheck | None
    feasible_sections: tuple[str, ...]
    rejected_sections: tuple[tuple[str, str], ...]


def select_lightest_section(
    *,
    member_id: str,
    sections: Sequence[SteelSection],
    material: SteelMaterial,
    axial_force_n: float,
    member_length_m: float,
    method: DesignMethod,
    effective_length_factor: float = 1.0,
    local_elements_confirmed_non_slender: bool = False,
) -> SectionSelection:
    """Select minimum gross-area section passing the implemented axial check.

    This is a restricted selector, not a complete steel-design optimizer.
    All candidates are assumed to have the same material and member length.
    """
    _positive_finite(member_length_m, "MEMBER_LENGTH")
    _positive_finite(effective_length_factor, "EFFECTIVE_LENGTH_FACTOR")
    material.validate()
    candidates: list[tuple[SteelSection, AxialMemberCheck]] = []
    rejected: list[tuple[str, str]] = []
    for section in sections:
        try:
            check = check_axial_member(
                member_id=member_id,
                section=section,
                material=material,
                axial_force_n=axial_force_n,
                method=method,
                effective_length_m=effective_length_factor * member_length_m,
                local_elements_confirmed_non_slender=local_elements_confirmed_non_slender,
            )
            if check.passes:
                candidates.append((section, check))
            else:
                rejected.append((section.designation, "AXIAL_CAPACITY_EXCEEDED"))
        except (TypeError, ValueError) as exc:
            rejected.append((getattr(section, "designation", "<invalid>"), str(exc)))
    candidates.sort(key=lambda pair: (pair[0].gross_area_m2, pair[0].designation))
    if not candidates:
        return SectionSelection(None, None, (), tuple(rejected))
    selected, check = candidates[0]
    return SectionSelection(
        selected, check,
        tuple(section.designation for section, _ in candidates),
        tuple(rejected),
    )
