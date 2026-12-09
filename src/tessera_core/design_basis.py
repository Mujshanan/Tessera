"""Versioned structural design-basis contract.

This module records project-specific design inputs. It does not select codes,
invent missing criteria, perform structural analysis, or establish compliance.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
import json
import math


def _text(value: object, field: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field}: text value required")
    if not value.strip():
        raise ValueError(f"{field}: value must not be blank")


_UNRESOLVED_MARKERS = (
    "to be confirmed", "to be selected", "confirm with", "tbd", "pending",
    "unknown", "placeholder", "example jurisdiction",
)


def _is_unresolved(value: str | None) -> bool:
    if value is None:
        return True
    normalized = value.casefold()
    return any(marker in normalized for marker in _UNRESOLVED_MARKERS)


def _optional_text(value: object, field: str) -> None:
    if value is not None:
        _text(value, field)


def _finite_positive(value: float, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field}: numeric value required")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field}: value must be finite and positive")


def _unique_ids(items, attribute: str, field: str) -> None:
    values = [getattr(item, attribute) for item in items]
    if len(values) != len(set(values)):
        raise ValueError(f"{field}_DUPLICATE")


@dataclass(frozen=True)
class DesignLoadCase:
    """A named action case; the canonical model carries its actual load data."""
    case_id: str
    action_type: str
    source: str
    description: str

    def validate(self) -> None:
        _text(self.case_id, "LOAD_CASE_ID")
        _text(self.action_type, "LOAD_CASE_ACTION_TYPE")
        _text(self.source, "LOAD_CASE_SOURCE")
        _text(self.description, "LOAD_CASE_DESCRIPTION")


@dataclass(frozen=True)
class DesignLoadCombination:
    """A declared combination with explicit case references and limit state."""
    combination_id: str
    case_ids: tuple[str, ...]
    expression: str
    limit_state: str
    source: str

    def validate(self, known_case_ids: set[str]) -> None:
        _text(self.combination_id, "LOAD_COMBINATION_ID")
        _text(self.expression, "LOAD_COMBINATION_EXPRESSION")
        _text(self.limit_state, "LOAD_COMBINATION_LIMIT_STATE")
        _text(self.source, "LOAD_COMBINATION_SOURCE")
        if self.limit_state not in {"ULS", "SLS", "OTHER"}:
            raise ValueError("LOAD_COMBINATION_LIMIT_STATE_INVALID")
        if not isinstance(self.case_ids, (tuple, list)) or not self.case_ids:
            raise ValueError("LOAD_COMBINATION_CASES_REQUIRED")
        for case_id in self.case_ids:
            _text(case_id, "LOAD_COMBINATION_CASE_ID")
            if case_id not in known_case_ids:
                raise ValueError(f"LOAD_COMBINATION_CASE_UNKNOWN:{case_id}")


@dataclass(frozen=True)
class ServiceabilityCriterion:
    """A project-declared serviceability limit; units and source are mandatory."""
    criterion_id: str
    response: str
    limit_value: float
    units: str
    source: str

    def validate(self) -> None:
        _text(self.criterion_id, "SERVICEABILITY_CRITERION_ID")
        _text(self.response, "SERVICEABILITY_RESPONSE")
        _finite_positive(self.limit_value, "SERVICEABILITY_LIMIT")
        _text(self.units, "SERVICEABILITY_UNITS")
        _text(self.source, "SERVICEABILITY_SOURCE")


@dataclass(frozen=True)
class StructuralDesignBasis:
    """Immutable project design basis, schema 0.1, with explicit SI units.

    Draft objects may be incomplete so missing project decisions can be
    recorded. Only a complete, approved object passes assert_ready_for_design.
    """
    basis_id: str
    project_id: str
    jurisdiction: str | None
    governing_code: str | None
    governing_code_edition: str | None
    loading_standard: str | None
    loading_standard_edition: str | None
    material_standard: str | None
    material_standard_edition: str | None
    design_method: str | None
    occupancy_or_use: str | None
    risk_category: str | None
    unit_system: str
    load_cases: tuple[DesignLoadCase, ...] = ()
    load_combinations: tuple[DesignLoadCombination, ...] = ()
    serviceability_criteria: tuple[ServiceabilityCriterion, ...] = ()
    design_life_years: float | None = None
    analysis_assumptions: tuple[str, ...] = ()
    status: str = "DRAFT"
    approved_by: str | None = None
    approved_at: str | None = None
    schema_version: str = "0.1"

    def validate(self) -> None:
        _text(self.basis_id, "BASIS_ID")
        _text(self.project_id, "PROJECT_ID")
        _text(self.schema_version, "SCHEMA_VERSION")
        if self.schema_version != "0.1":
            raise ValueError("DESIGN_BASIS_SCHEMA_UNSUPPORTED")
        _text(self.unit_system, "UNIT_SYSTEM")
        if self.unit_system != "SI":
            raise ValueError("DESIGN_BASIS_V0_1_REQUIRES_SI")
        if self.status not in {"DRAFT", "IN_REVIEW", "APPROVED"}:
            raise ValueError("DESIGN_BASIS_STATUS_INVALID")

        optional_fields = (
            ("jurisdiction", self.jurisdiction),
            ("governing_code", self.governing_code),
            ("governing_code_edition", self.governing_code_edition),
            ("loading_standard", self.loading_standard),
            ("loading_standard_edition", self.loading_standard_edition),
            ("material_standard", self.material_standard),
            ("material_standard_edition", self.material_standard_edition),
            ("design_method", self.design_method),
            ("occupancy_or_use", self.occupancy_or_use),
            ("risk_category", self.risk_category),
            ("approved_by", self.approved_by),
            ("approved_at", self.approved_at),
        )
        for field, value in optional_fields:
            _optional_text(value, field.upper())

        if self.design_method is not None and self.design_method not in {
            "LRFD", "ASD", "LIMIT_STATE", "OTHER"
        }:
            raise ValueError("DESIGN_METHOD_INVALID")
        if self.design_life_years is not None:
            _finite_positive(self.design_life_years, "DESIGN_LIFE_YEARS")

        for field, records, expected_type in (
            ("LOAD_CASES", self.load_cases, DesignLoadCase),
            ("LOAD_COMBINATIONS", self.load_combinations, DesignLoadCombination),
            ("SERVICEABILITY_CRITERIA", self.serviceability_criteria, ServiceabilityCriterion),
        ):
            if not isinstance(records, (tuple, list)):
                raise TypeError(f"{field}_MUST_BE_A_SEQUENCE")
            if any(not isinstance(record, expected_type) for record in records):
                raise TypeError(f"{field}_RECORD_TYPE_INVALID")

        for item in self.load_cases:
            item.validate()
        _unique_ids(self.load_cases, "case_id", "LOAD_CASE_ID")
        known_case_ids = {item.case_id for item in self.load_cases}

        for item in self.load_combinations:
            item.validate(known_case_ids)
        _unique_ids(self.load_combinations, "combination_id", "LOAD_COMBINATION_ID")

        for item in self.serviceability_criteria:
            item.validate()
        _unique_ids(
            self.serviceability_criteria, "criterion_id", "SERVICEABILITY_CRITERION_ID"
        )

        if not isinstance(self.analysis_assumptions, (tuple, list)):
            raise TypeError("ANALYSIS_ASSUMPTIONS_MUST_BE_A_SEQUENCE")
        for assumption in self.analysis_assumptions:
            _text(assumption, "ANALYSIS_ASSUMPTION")

        if self.status == "APPROVED":
            if self.approved_by is None or self.approved_at is None:
                raise ValueError("APPROVAL_METADATA_REQUIRED")
            try:
                timestamp = datetime.fromisoformat(self.approved_at.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("APPROVAL_TIMESTAMP_INVALID") from exc
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("APPROVAL_TIMESTAMP_MUST_INCLUDE_TIMEZONE")
            if self.readiness_gaps():
                raise ValueError("APPROVED_DESIGN_BASIS_INCOMPLETE")

    def readiness_gaps(self) -> tuple[str, ...]:
        """Return missing project decisions; never fill them with defaults."""
        required = (
            ("jurisdiction", self.jurisdiction),
            ("governing_code", self.governing_code),
            ("governing_code_edition", self.governing_code_edition),
            ("loading_standard", self.loading_standard),
            ("loading_standard_edition", self.loading_standard_edition),
            ("material_standard", self.material_standard),
            ("material_standard_edition", self.material_standard_edition),
            ("design_method", self.design_method),
            ("occupancy_or_use", self.occupancy_or_use),
            ("risk_category", self.risk_category),
        )
        gaps = [
            field for field, value in required
            if not isinstance(value, str) or not value.strip() or _is_unresolved(value)
        ]
        if not self.load_cases:
            gaps.append("load_cases")
        if not self.load_combinations:
            gaps.append("load_combinations")
        if not self.serviceability_criteria:
            gaps.append("serviceability_criteria")
        return tuple(gaps)

    def assert_ready_for_design(self) -> None:
        """Fail closed unless the basis is complete and explicitly approved."""
        self.validate()
        gaps = self.readiness_gaps()
        if gaps:
            raise ValueError("DESIGN_BASIS_INCOMPLETE:" + ",".join(gaps))
        if self.status != "APPROVED":
            raise ValueError("DESIGN_BASIS_NOT_APPROVED")

    def fingerprint(self) -> str:
        """Return a deterministic content fingerprint, not an approval signature."""
        self.validate()
        encoded = json.dumps(
            asdict(self), sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        return sha256(encoded).hexdigest()
