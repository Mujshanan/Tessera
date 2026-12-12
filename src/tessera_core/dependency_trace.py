"""Runtime dependency-read recorder for the bounded CAL IR evaluator.

Only reads routed through TrackedState are recorded. Arbitrary Python and
unwrapped library internals are outside this recorder's assurance boundary.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass
class TrackedState:
    values: Mapping[str, Any]
    reads: set[str] = field(default_factory=set)

    def read(self, key: str) -> Any:
        if key not in self.values:
            raise KeyError(f"UNRESOLVED_STATE_INPUT:{key}")
        self.reads.add(key)
        return self.values[key]


@dataclass(frozen=True)
class TraceAudit:
    complete_for_execution: bool
    missing_from_extracted: frozenset[str]
    extracted_not_read: frozenset[str]


def audit_dependency_trace(
    extracted_deps: set[str],
    traced_reads: set[str],
) -> TraceAudit:
    """A runtime read absent from static extraction blocks dependency completeness."""
    missing = frozenset(traced_reads - extracted_deps)
    return TraceAudit(
        complete_for_execution=not missing,
        missing_from_extracted=missing,
        extracted_not_read=frozenset(extracted_deps - traced_reads),
    )
