"""Versioned, JSON-safe contracts for read-only ETABS inspection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


CONTRACT_VERSION = "tessera.etabs.inspection.v1"


@dataclass(frozen=True, slots=True)
class StoryRecord:
    name: str
    elevation: float
    height: float
    is_master: bool | None = None
    similar_to: str | None = None


@dataclass(frozen=True, slots=True)
class ModelInspection:
    contract_version: str
    application: str
    application_version: str
    model_path: str
    present_units: str
    stories: tuple[StoryRecord, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class AdapterError:
    contract_version: str
    code: str
    operation: str
    message: str
    api_return_code: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
