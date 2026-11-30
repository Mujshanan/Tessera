"""Narrow adapter port used by the inspection use case."""

from __future__ import annotations

from typing import Protocol

from .contracts import ModelInspection


class EtabsInspectionPort(Protocol):
    def inspect_active_model(self) -> ModelInspection:
        """Return read-only metadata for the currently active ETABS model."""
        ...
