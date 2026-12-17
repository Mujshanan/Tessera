"""Fail-closed routing for versioned engineering template variants.

This module routes validated payloads to registered template implementations.
It does not contain structural design equations or replace engineering review.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
import json
import math
import re
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError, field_validator


class TemplateVerdict(StrEnum):
    ABSTAIN = "ABSTAIN"
    FAIL = "FAIL"
    PASS = "PASS"


def combine_verdicts(verdicts: tuple[TemplateVerdict, ...] | list[TemplateVerdict]) -> TemplateVerdict:
    """Combine check results using ABSTAIN > FAIL > PASS precedence."""
    if not verdicts:
        return TemplateVerdict.ABSTAIN
    if TemplateVerdict.ABSTAIN in verdicts:
        return TemplateVerdict.ABSTAIN
    if TemplateVerdict.FAIL in verdicts:
        return TemplateVerdict.FAIL
    return TemplateVerdict.PASS


class TemplateRunPayload(BaseModel):
    """Strict transport contract; scope is computed by the registry, never trusted from input."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    member_id: StrictStr = Field(min_length=1)
    template_id: StrictStr = Field(min_length=1)
    template_version: StrictStr = Field(min_length=1)
    variant: StrictStr = Field(min_length=1)
    params: dict[str, Any]
    box_radii: dict[str, float] = Field(default_factory=dict)

    @field_validator("params")
    @classmethod
    def params_must_be_finite_json_scalars(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise TypeError("params must be an object")
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise ValueError("parameter names must be non-empty strings")
            if isinstance(item, bool) or not isinstance(item, (int, float, str)):
                raise ValueError(f"parameter {key!r} must be a finite number or string")
            if isinstance(item, float) and not math.isfinite(item):
                raise ValueError(f"parameter {key!r} must be finite")
        return value

    @field_validator("box_radii")
    @classmethod
    def radii_must_be_finite_nonnegative(cls, value: dict[str, float]) -> dict[str, float]:
        for key, radius in value.items():
            if not key or isinstance(radius, bool) or not isinstance(radius, (int, float)):
                raise ValueError("box radii require named numeric parameters")
            if not math.isfinite(radius) or radius < 0:
                raise ValueError(f"box radius {key!r} must be finite and non-negative")
        return value


@dataclass(frozen=True)
class ScopeDecision:
    accepted: bool
    reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.accepted, bool):
            raise TypeError("scope accepted flag must be boolean")
        if not self.accepted and not self.reasons:
            raise ValueError("scope rejection requires at least one reason")

    @classmethod
    def accept(cls) -> "ScopeDecision":
        return cls(True, ())

    @classmethod
    def abstain(cls, *reasons: str) -> "ScopeDecision":
        return cls(False, tuple(reasons) or ("SCOPE_NOT_ESTABLISHED",))


@dataclass(frozen=True)
class EngineeringResult:
    verdict: TemplateVerdict
    dcr: float | None
    clause_id: str
    reasons: tuple[str, ...] = ()
    quantities: Mapping[str, float] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.verdict, TemplateVerdict):
            raise TypeError("verdict must be a TemplateVerdict")
        if not self.clause_id:
            raise ValueError("clause_id is required")
        if self.dcr is not None and (
            isinstance(self.dcr, bool)
            or not isinstance(self.dcr, (int, float))
            or not math.isfinite(self.dcr)
            or self.dcr < 0
        ):
            raise ValueError("dcr must be finite and non-negative, or None")
        if self.verdict in {TemplateVerdict.PASS, TemplateVerdict.FAIL} and self.dcr is None:
            raise ValueError("PASS and FAIL require a verified DCR")
        if self.verdict is TemplateVerdict.ABSTAIN and not self.reasons:
            raise ValueError("ABSTAIN requires at least one reason")
        if self.quantities is not None:
            for name, value in self.quantities.items():
                if not name or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError("quantities must have names and finite numeric values")


ScopeValidator = Callable[[TemplateRunPayload], ScopeDecision]
VariantEvaluator = Callable[[TemplateRunPayload], EngineeringResult]


@dataclass(frozen=True)
class VariantDefinition:
    variant_id: str
    required_params: frozenset[str]
    scope_validator: ScopeValidator
    evaluator: VariantEvaluator


@dataclass(frozen=True)
class TemplateDefinition:
    template_id: str
    template_version: str
    contract_sha256: str
    implementation_sha256: str
    scope_validator: ScopeValidator
    variants: Mapping[str, VariantDefinition]

    def __post_init__(self) -> None:
        if not self.template_id or not self.template_version:
            raise ValueError("template identity and version are required")
        for name, digest in (("contract_sha256", self.contract_sha256),
                             ("implementation_sha256", self.implementation_sha256)):
            if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
                raise ValueError(f"{name} must be a lowercase SHA-256 hex digest")
        copied = dict(self.variants)
        if not copied:
            raise ValueError("a template must register at least one variant")
        if set(copied) != {item.variant_id for item in copied.values()}:
            raise ValueError("variant registry keys must match variant IDs")
        for item in copied.values():
            if not callable(item.scope_validator) or not callable(item.evaluator):
                raise TypeError("variant scope validator and evaluator must be callable")
            if any(not isinstance(name, str) or not name for name in item.required_params):
                raise ValueError("required parameter names must be non-empty strings")
        object.__setattr__(self, "variants", MappingProxyType(copied))


@dataclass(frozen=True)
class RoutingResult:
    verdict: TemplateVerdict
    template_id: str | None
    template_version: str | None
    variant: str | None
    engineering_result: EngineeringResult | None
    input_sha256: str | None = None
    contract_sha256: str | None = None
    implementation_sha256: str | None = None
    reasons: tuple[str, ...] = ()


class TemplateRegistry:
    """Immutable-by-registration registry with fail-closed variant routing."""

    def __init__(self) -> None:
        self._templates: dict[tuple[str, str], TemplateDefinition] = {}

    def register(self, template: TemplateDefinition) -> None:
        key = (template.template_id, template.template_version)
        if key in self._templates:
            raise ValueError(f"duplicate template registration: {key}")
        self._templates[key] = template

    def dispatch(self, raw_payload: Mapping[str, Any]) -> RoutingResult:
        try:
            payload = TemplateRunPayload.model_validate(raw_payload)
        except (ValidationError, TypeError, ValueError) as exc:
            return self._abstain(None, None, None, (f"INVALID_INPUT_SCHEMA:{type(exc).__name__}",))

        input_sha256 = sha256(json.dumps(
            payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")).hexdigest()
        key = (payload.template_id, payload.template_version)
        template = self._templates.get(key)
        if template is None:
            return self._abstain(payload.template_id, payload.template_version, payload.variant,
                                 ("UNKNOWN_TEMPLATE_OR_VERSION",))

        variant = template.variants.get(payload.variant)
        if variant is None:
            return self._abstain(template.template_id, template.template_version, payload.variant,
                                 (f"UNSUPPORTED_VARIANT:{payload.variant}",))

        unknown_radius_axes = set(payload.box_radii) - set(payload.params)
        if unknown_radius_axes:
            return self._abstain(template.template_id, template.template_version, payload.variant,
                                 (f"UNKNOWN_BOX_AXES:{','.join(sorted(unknown_radius_axes))}",))
        for axis in payload.box_radii:
            value = payload.params[axis]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return self._abstain(template.template_id, template.template_version, payload.variant,
                                     (f"NON_NUMERIC_BOX_AXIS:{axis}",))

        missing = variant.required_params - set(payload.params)
        if missing:
            return self._abstain(template.template_id, template.template_version, payload.variant,
                                 (f"MISSING_REQUIRED_PARAMETERS:{','.join(sorted(missing))}",))

        # Scope is computed from registered validators. Payload flags cannot override it.
        for validator in (template.scope_validator, variant.scope_validator):
            try:
                decision = validator(payload)
            except Exception as exc:  # Fail closed on validator defects.
                return self._abstain(template.template_id, template.template_version, payload.variant,
                                     (f"SCOPE_VALIDATOR_ERROR:{type(exc).__name__}",))
            if not isinstance(decision, ScopeDecision) or not decision.accepted:
                reasons = decision.reasons if isinstance(decision, ScopeDecision) else ("INVALID_SCOPE_DECISION",)
                return self._abstain(template.template_id, template.template_version, payload.variant, reasons)

        try:
            result = variant.evaluator(payload)
            if not isinstance(result, EngineeringResult):
                raise TypeError("variant evaluator must return EngineeringResult")
        except Exception as exc:  # Execution defects are not engineering FAIL results.
            return self._abstain(template.template_id, template.template_version, payload.variant,
                                 (f"ENGINEERING_EVALUATION_ERROR:{type(exc).__name__}",))

        return RoutingResult(
            verdict=result.verdict,
            template_id=template.template_id,
            template_version=template.template_version,
            variant=payload.variant,
            engineering_result=result,
            input_sha256=input_sha256,
            contract_sha256=template.contract_sha256,
            implementation_sha256=template.implementation_sha256,
            reasons=result.reasons,
        )

    @staticmethod
    def _abstain(template_id, template_version, variant, reasons) -> RoutingResult:
        return RoutingResult(
            verdict=TemplateVerdict.ABSTAIN,
            template_id=template_id,
            template_version=template_version,
            variant=variant,
            engineering_result=None,
            reasons=tuple(reasons),
        )
