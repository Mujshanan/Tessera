"""Bounded analytical moment-envelope recovery from declared 2D beam equilibrium.

This module supports piecewise-constant or piecewise-linear transverse load
intensity on a straight member. It is not a general OpenSees force recovery
routine. Inputs must be tied by the caller to immutable model/load/end-action
evidence digests. Unsupported load polynomials fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import re
from typing import Mapping, Sequence


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SUPPORTED_FORMULATION = "EULER_BERNOULLI_2D_EQUILIBRIUM_RECOVERY_0.1"


class MomentEnvelopeAbstain(ValueError):
    """Raised when the requested recovery is outside the declared support."""


@dataclass(frozen=True)
class LoadInterval:
    """A contiguous interval; q coefficients are ascending in (x - x_start)."""

    x_start: float
    x_end: float
    q_coefficients: tuple[float, ...]


@dataclass(frozen=True)
class RecoveryProvenance:
    """Caller-supplied immutable evidence identities; not authenticated here."""

    model_artifact_sha256: str
    model_fingerprint_sha256: str
    geometry_sha256: str
    load_sha256: str
    end_actions_sha256: str
    analysis_result_sha256: str
    solver: str
    solver_version: str
    member_id: str
    load_combination_id: str
    moment_component: str
    units: str
    local_axis_id: str
    formulation_id: str = _SUPPORTED_FORMULATION

    @classmethod
    def from_artifacts(
        cls,
        *,
        model_artifact: Mapping[str, object],
        geometry_artifact: Mapping[str, object],
        load_artifact: Mapping[str, object],
        end_actions_artifact: Mapping[str, object],
        model_fingerprint_sha256: str,
        analysis_result_sha256: str,
        solver: str,
        solver_version: str,
        member_id: str,
        load_combination_id: str,
        moment_component: str,
        units: str,
        local_axis_id: str,
    ) -> "RecoveryProvenance":
        """Create content hashes from the actual JSON-compatible evidence payloads.

        The caller must source these payloads from the analysis/model adapter.
        Hashing proves payload identity, not authenticity or solver correctness.
        """
        payloads = {
            "model": model_artifact,
            "geometry": geometry_artifact,
            "load": load_artifact,
            "end_actions": end_actions_artifact,
        }
        hashes = {
            name: canonical_artifact_sha256(payload)
            for name, payload in payloads.items()
        }
        return cls(
            model_artifact_sha256=hashes["model"],
            model_fingerprint_sha256=model_fingerprint_sha256,
            geometry_sha256=hashes["geometry"],
            load_sha256=hashes["load"],
            end_actions_sha256=hashes["end_actions"],
            analysis_result_sha256=analysis_result_sha256,
            solver=solver,
            solver_version=solver_version,
            member_id=member_id,
            load_combination_id=load_combination_id,
            moment_component=moment_component,
            units=units,
            local_axis_id=local_axis_id,
        )


def canonical_artifact_sha256(payload: Mapping[str, object]) -> str:
    """Hash a JSON evidence object using stable, finite canonical encoding."""
    if not isinstance(payload, Mapping) or not payload:
        raise MomentEnvelopeAbstain("EVIDENCE_ARTIFACT_MUST_BE_NONEMPTY_OBJECT")
    try:
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise MomentEnvelopeAbstain("EVIDENCE_ARTIFACT_NOT_CANONICAL_JSON") from exc
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class MomentPolynomialInterval:
    x_start: float
    x_end: float
    start_shear: float
    start_moment: float
    q0: float
    q1: float

    def moment_at(self, x: float) -> float:
        s = x - self.x_start
        return (
            self.start_moment + self.start_shear * s
            - 0.5 * self.q0 * s * s
            - self.q1 * s * s * s / 6.0
        )


@dataclass(frozen=True)
class F1MomentOrdinates:
    segment_start: float
    segment_end: float
    m_max_abs: float
    m_quarter_abs: float
    m_midspan_abs: float
    m_three_quarter_abs: float


@dataclass(frozen=True)
class MomentEnvelopeResult:
    status: str
    member_length: float
    maximum_absolute_moment: float
    signed_moment_at_maximum: float
    x_at_maximum: float
    candidate_points: tuple[tuple[float, float], ...]
    moment_intervals: tuple[MomentPolynomialInterval, ...]
    terminal_shear: float
    terminal_moment: float
    provenance: RecoveryProvenance

    def moment_at(self, x: float) -> float:
        x = _finite(x, "moment_query_x")
        if x < 0.0 or x > self.member_length:
            raise MomentEnvelopeAbstain("MOMENT_QUERY_OUTSIDE_MEMBER")
        for interval in self.moment_intervals:
            if interval.x_start <= x <= interval.x_end:
                return interval.moment_at(x)
        raise MomentEnvelopeAbstain("MOMENT_QUERY_NOT_COVERED")

    def f1_1_segment_ordinates(
        self, segment_start: float, segment_end: float
    ) -> F1MomentOrdinates:
        """Return exact F1-1 quarter ordinates and continuous |M| maximum.

        This is a numerical evidence payload only. The caller must bind it to
        the solver result hash and the matching AISC analysis identity before
        constructing a code-contract object.
        """
        a = _finite(segment_start, "segment_start")
        b = _finite(segment_end, "segment_end")
        if a < 0.0 or b <= a or b > self.member_length:
            raise MomentEnvelopeAbstain("F1_SEGMENT_BOUNDS_INVALID")
        length = b - a
        q1 = abs(self.moment_at(a + 0.25 * length))
        mid = abs(self.moment_at(a + 0.50 * length))
        q3 = abs(self.moment_at(a + 0.75 * length))
        candidates = [abs(self.moment_at(a)), abs(self.moment_at(b))]
        candidates.extend(
            abs(moment)
            for x, moment in self.candidate_points
            if a < x < b
        )
        return F1MomentOrdinates(
            segment_start=a,
            segment_end=b,
            m_max_abs=max(candidates),
            m_quarter_abs=q1,
            m_midspan_abs=mid,
            m_three_quarter_abs=q3,
        )


def _finite(value: float, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MomentEnvelopeAbstain(f"{field}: NON_NUMERIC")
    value = float(value)
    if not math.isfinite(value):
        raise MomentEnvelopeAbstain(f"{field}: NONFINITE")
    return value


def _validate_provenance(p: RecoveryProvenance) -> None:
    if p.formulation_id != _SUPPORTED_FORMULATION:
        raise MomentEnvelopeAbstain("UNSUPPORTED_FORMULATION")
    for name in (
        "model_artifact_sha256",
        "model_fingerprint_sha256",
        "geometry_sha256",
        "load_sha256",
        "end_actions_sha256",
        "analysis_result_sha256",
    ):
        value = getattr(p, name)
        if not isinstance(value, str) or not _SHA256.fullmatch(value):
            raise MomentEnvelopeAbstain(f"PROVENANCE_{name.upper()}_INVALID")
    if not all(
        isinstance(value, str) and value.strip()
        for value in (
            p.solver,
            p.solver_version,
            p.member_id,
            p.load_combination_id,
            p.moment_component,
            p.units,
            p.local_axis_id,
        )
    ):
        raise MomentEnvelopeAbstain("PROVENANCE_IDENTITY_OR_UNITS_MISSING")


def _roots_of_shear(v0: float, q0: float, q1: float, length: float) -> list[float]:
    # V(s) = v0 - q0*s - q1*s^2/2, with s measured from interval start.
    a, b, c = -0.5 * q1, -q0, v0
    scale = max(1.0, abs(a) * length * length, abs(b) * length, abs(c))
    eps = 1e-13 * scale
    if abs(a) <= eps:
        if abs(b) <= eps:
            return []
        return [-c / b]
    discriminant = b * b - 4.0 * a * c
    if discriminant < -eps * scale:
        return []
    discriminant = max(0.0, discriminant)
    root_disc = math.sqrt(discriminant)
    # Stable quadratic formula, with a repeated-root fallback.
    q = -0.5 * (b + math.copysign(root_disc, b))
    if q == 0.0:
        return [-b / (2.0 * a)]
    return [q / a, c / q]


def recover_continuous_moment_envelope(
    *,
    member_length: float,
    intervals: Sequence[LoadInterval],
    start_shear: float,
    start_moment: float,
    expected_end_shear: float,
    expected_end_moment: float,
    provenance: RecoveryProvenance,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-8,
) -> MomentEnvelopeResult:
    """Recover M(x) and its exact polynomial extrema for supported q(x).

    Sign convention: dV/dx = -q(x), dM/dx = V(x). The load q and shear V
    share the declared local transverse axis; moment is about local z.
    q(s)=q0+q1*s on each interval. The envelope candidates are all interval
    endpoints plus every interior real root of V=M' in that interval.
    """
    _validate_provenance(provenance)
    length = _finite(member_length, "member_length")
    v = _finite(start_shear, "start_shear")
    m = _finite(start_moment, "start_moment")
    end_v = _finite(expected_end_shear, "expected_end_shear")
    end_m = _finite(expected_end_moment, "expected_end_moment")
    atol = _finite(absolute_tolerance, "absolute_tolerance")
    rtol = _finite(relative_tolerance, "relative_tolerance")
    if length <= 0 or atol < 0 or rtol < 0:
        raise MomentEnvelopeAbstain("INVALID_LENGTH_OR_TOLERANCE")
    if not intervals:
        raise MomentEnvelopeAbstain("LOAD_INTERVALS_EMPTY")

    cursor = 0.0
    candidates: list[tuple[float, float]] = [(0.0, m)]
    moment_intervals: list[MomentPolynomialInterval] = []
    for index, segment in enumerate(intervals):
        a = _finite(segment.x_start, f"interval_{index}_x_start")
        b = _finite(segment.x_end, f"interval_{index}_x_end")
        if abs(a - cursor) > atol or b <= a or b > length + atol:
            raise MomentEnvelopeAbstain("LOAD_INTERVALS_NOT_CONTIGUOUS_PARTITION")
        coeffs = tuple(_finite(c, f"interval_{index}_q") for c in segment.q_coefficients)
        if len(coeffs) not in (1, 2):
            raise MomentEnvelopeAbstain("LOAD_POLYNOMIAL_DEGREE_UNSUPPORTED")
        q0 = coeffs[0]
        q1 = coeffs[1] if len(coeffs) == 2 else 0.0
        span = b - a
        # Freeze the interval's initial actions. Updating v before evaluating
        # moment(span) would otherwise make the moment use the terminal shear.
        interval_v0 = v
        interval_m0 = m
        moment_intervals.append(
            MomentPolynomialInterval(
                x_start=a,
                x_end=b,
                start_shear=interval_v0,
                start_moment=interval_m0,
                q0=q0,
                q1=q1,
            )
        )

        def shear(s: float) -> float:
            return interval_v0 - q0 * s - 0.5 * q1 * s * s

        def moment(s: float) -> float:
            return interval_m0 + interval_v0 * s - 0.5 * q0 * s * s - (q1 * s * s * s) / 6.0

        local_points = [0.0, span]
        for root in _roots_of_shear(v, q0, q1, span):
            if math.isfinite(root) and atol < root < span - atol:
                local_points.append(root)
        for s in sorted(set(local_points)):
            candidates.append((a + s, moment(s)))

        next_v = shear(span)
        next_m = moment(span)
        v, m = next_v, next_m
        cursor = b

    if abs(cursor - length) > atol:
        raise MomentEnvelopeAbstain("LOAD_INTERVALS_DO_NOT_COVER_MEMBER")
    shear_scale = max(1.0, abs(v), abs(end_v))
    moment_scale = max(1.0, abs(m), abs(end_m))
    if abs(v - end_v) > atol + rtol * shear_scale:
        raise MomentEnvelopeAbstain("TERMINAL_SHEAR_EQUILIBRIUM_MISMATCH")
    if abs(m - end_m) > atol + rtol * moment_scale:
        raise MomentEnvelopeAbstain("TERMINAL_MOMENT_EQUILIBRIUM_MISMATCH")

    # Deterministic tie break: earliest x among equal absolute maxima.
    x_max, m_max = max(candidates, key=lambda item: (abs(item[1]), -item[0]))
    return MomentEnvelopeResult(
        status="ANALYTIC_EQUILIBRIUM_RECOVERY_BOUNDED",
        member_length=length,
        maximum_absolute_moment=abs(m_max),
        signed_moment_at_maximum=m_max,
        x_at_maximum=x_max,
        candidate_points=tuple(candidates),
        moment_intervals=tuple(moment_intervals),
        terminal_shear=v,
        terminal_moment=m,
        provenance=provenance,
    )
