"""Bounded, state-dependent dependency semantics for CAL certificates.

This module deliberately supports a small declarative predicate language. It is
not a general Python dependency analyser. Conditional guard inputs are explicit
dependencies even when their guarded edge is inactive.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class DepKind(str, Enum):
    DIRECT = "direct"
    CONDITIONAL = "conditional"
    CONFIG = "config"
    EXTERNAL_REQ = "external_req"
    GUARD = "guard"


class DepState(str, Enum):
    RESOLVED = "resolved"
    MISSING = "missing"
    STALE = "stale"


class Disposition(str, Enum):
    INHERITED = "inherited"
    REVALIDATE = "revalidate"
    WITHDRAWN = "withdrawn"
    ABSTAIN = "abstain"


@dataclass(frozen=True)
class Predicate:
    """A bounded guard: equals, not_equals, or numeric_gte on one state key."""
    key: str
    operator: str
    expected: Any
    expected_key: str | None = None

    def evaluate(self, values: Mapping[str, Any]) -> bool:
        if self.key not in values:
            raise KeyError(f"UNRESOLVED_GUARD_INPUT:{self.key}")
        actual = values[self.key]
        expected = self.expected
        if self.expected_key is not None:
            if self.expected_key not in values:
                raise KeyError(f"UNRESOLVED_GUARD_INPUT:{self.expected_key}")
            expected = values[self.expected_key]
        if self.operator == "equals":
            return actual == expected
        if self.operator == "not_equals":
            return actual != expected
        if self.operator == "numeric_gte":
            return float(actual) >= float(expected)
        raise ValueError(f"UNSUPPORTED_GUARD_OPERATOR:{self.operator}")


@dataclass(frozen=True)
class DepEdge:
    src: str
    dst: str
    kind: DepKind = DepKind.DIRECT
    guard: Predicate | None = None
    guard_deps: tuple[str, ...] = ()


@dataclass
class DependencyGraph:
    edges: list[DepEdge] = field(default_factory=list)

    def add(self, edge: DepEdge) -> None:
        if edge.kind == DepKind.CONDITIONAL and edge.guard is None:
            raise ValueError("CONDITIONAL_EDGE_REQUIRES_GUARD")
        if edge.kind != DepKind.CONDITIONAL and edge.guard is not None:
            raise ValueError("GUARD_ONLY_VALID_ON_CONDITIONAL_EDGE")
        if edge.kind == DepKind.CONDITIONAL:
            required = {edge.guard.key}
            if edge.guard.expected_key is not None:
                required.add(edge.guard.expected_key)
            if not required.issubset(set(edge.guard_deps)):
                raise ValueError("CONDITIONAL_GUARD_INPUTS_MUST_BE_EXPLICIT_DEPENDENCIES")
        self.edges.append(edge)

    def active(self, edge: DepEdge, values: Mapping[str, Any]) -> bool:
        return edge.guard is None or edge.guard.evaluate(values)

    def effective_deps(self, cert: str, values: Mapping[str, Any]) -> set[str]:
        """Return transitive active dependencies plus every conditional guard input."""
        adjacency: dict[str, list[DepEdge]] = {}
        for edge in self.edges:
            adjacency.setdefault(edge.src, []).append(edge)
        seen: set[str] = set()
        pending = [cert]
        visited: set[str] = set()
        while pending:
            src = pending.pop()
            if src in visited:
                continue
            visited.add(src)
            for edge in adjacency.get(src, ()):
                # Guard inputs are dependencies regardless of branch activity.
                for guard_dep in edge.guard_deps:
                    if guard_dep != cert and guard_dep not in seen:
                        seen.add(guard_dep)
                        pending.append(guard_dep)
                if self.active(edge, values) and edge.dst != cert and edge.dst not in seen:
                    seen.add(edge.dst)
                    pending.append(edge.dst)
        return seen

    def active_signature(self, cert: str, values: Mapping[str, Any]) -> set[tuple[str, str, str]]:
        """Active reachable edge identities; excludes unrelated graph regions."""
        adjacency: dict[str, list[DepEdge]] = {}
        for edge in self.edges:
            adjacency.setdefault(edge.src, []).append(edge)
        reached = {cert}
        pending = [cert]
        signature: set[tuple[str, str, str]] = set()
        while pending:
            src = pending.pop()
            for edge in adjacency.get(src, ()):
                # Guard dependencies are always active semantic dependencies.
                for guard_dep in edge.guard_deps:
                    signature.add((src, guard_dep, DepKind.GUARD.value))
                    if guard_dep not in reached:
                        reached.add(guard_dep)
                        pending.append(guard_dep)
                if self.active(edge, values):
                    signature.add((src, edge.dst, edge.kind.value))
                    if edge.dst not in reached:
                        reached.add(edge.dst)
                        pending.append(edge.dst)
        return signature

    def inheritance_disposition(
        self,
        cert: str,
        old_values: Mapping[str, Any],
        new_values: Mapping[str, Any],
        old_status: Mapping[str, DepState],
        new_status: Mapping[str, DepState],
    ) -> Disposition:
        """Conservative state-evolution decision; never infers FAIL from missing data."""
        try:
            old_deps = self.effective_deps(cert, old_values)
            new_deps = self.effective_deps(cert, new_values)
            old_sig = self.active_signature(cert, old_values)
            new_sig = self.active_signature(cert, new_values)
        except (KeyError, TypeError, ValueError):
            return Disposition.ABSTAIN

        for dep in old_deps | new_deps:
            if old_status.get(dep) != DepState.RESOLVED or new_status.get(dep) != DepState.RESOLVED:
                return Disposition.ABSTAIN
        if old_deps != new_deps or old_sig != new_sig:
            return Disposition.REVALIDATE
        for dep in old_deps:
            if dep not in old_values or dep not in new_values:
                return Disposition.ABSTAIN
            if old_values[dep] != new_values[dep]:
                return Disposition.REVALIDATE
        return Disposition.INHERITED


def build_two_layer_truss_graph() -> DependencyGraph:
    """Dependency contract for the bounded M3 linear-elastic truss workflow."""
    graph = DependencyGraph()
    l1 = "L1_SOLVE_CERT"
    l2 = "L2_ACCEPT_CERT"
    for node, kind in (
        ("geometry", DepKind.DIRECT),
        ("connectivity", DepKind.DIRECT),
        ("material_E", DepKind.DIRECT),
        ("section_area", DepKind.DIRECT),
        ("supports", DepKind.DIRECT),
        ("loads", DepKind.DIRECT),
        ("solver_config", DepKind.CONFIG),
        ("analysis_assumptions", DepKind.EXTERNAL_REQ),
        ("mesh_or_element_formulation", DepKind.CONFIG),
        ("dsm_result", DepKind.DIRECT),
        ("opensees_result", DepKind.DIRECT),
        ("cross_solver_tolerance", DepKind.CONFIG),
    ):
        graph.add(DepEdge(l1, node, kind))
    graph.add(DepEdge(l2, l1, DepKind.DIRECT))
    graph.add(DepEdge(l2, "allowable_disp", DepKind.DIRECT))
    graph.add(DepEdge(l2, "code_clause_id", DepKind.EXTERNAL_REQ))
    return graph
