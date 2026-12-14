"""The sole Tessera graph executor: compile the canonical graph to WorkflowEngine."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any, Callable, Protocol

from tessera_core.graph_contract import NodeType, WorkflowGraph, _check_port_value, _freeze_json, _thaw_json
from tessera_core.workflow import TaskDef, WorkflowEngine

NodeHandler = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]


class CALGraphGate(Protocol):
    """Fail-closed CAL boundary for canonical Tessera graph executions.

    Implementations must persist admission before execution and verify the
    resulting execution/evidence closure afterwards. The runtime validates
    response bindings; it does not treat this protocol as a CAL implementation.
    """

    def admit_graph(self, *, binding: Mapping[str, Any],
                    binding_hash: str) -> Mapping[str, Any]: ...

    def verify_graph(self, *, admission: Mapping[str, Any],
                     binding: Mapping[str, Any],
                     execution: Mapping[str, Any]) -> Mapping[str, Any]: ...


def _validate_value(value: Any, data_type: str, label: str) -> None:
    from tessera_core.graph_contract import _check_value
    try:
        _check_value(value, data_type, label)
    except ValueError as exc:
        raise TypeError(str(exc)) from exc


def _validate_port_value(value: Any, port: Any, label: str) -> None:
    try:
        _check_port_value(value, port, label)
    except ValueError as exc:
        raise TypeError(str(exc)) from exc


@dataclass(frozen=True, slots=True)
class NodeImplementation:
    type_id: str
    version: str
    implementation_ref: str
    environment: str
    handler: NodeHandler
    cache_scope: str = "shared"

    def __post_init__(self) -> None:
        for name in ("type_id", "version", "implementation_ref", "environment", "cache_scope"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not callable(self.handler):
            raise TypeError("handler must be callable")
        if self.cache_scope not in {"run", "revision", "project", "shared"}:
            raise ValueError(f"Unsupported cache scope: {self.cache_scope}")


class NodeRegistry:
    """Explicit allowlist of executable implementations; never loads graph-supplied code."""
    def __init__(
        self, *, capabilities: tuple[str, ...] | set[str] = (),
        allowed_execution_classes: tuple[str, ...] | set[str] = ("pure",),
        allowed_determinism_policies: tuple[str, ...] | set[str] = ("deterministic",),
    ) -> None:
        self._implementations: dict[tuple[str, str], NodeImplementation] = {}
        self.capabilities = frozenset(capabilities)
        self.allowed_execution_classes = frozenset(allowed_execution_classes)
        self.allowed_determinism_policies = frozenset(allowed_determinism_policies)
        if any(not isinstance(item, str) or not item.strip() for item in self.capabilities):
            raise ValueError("registry capabilities must be non-empty strings")
        if not self.allowed_execution_classes.issubset({"pure", "io", "solver", "external"}):
            raise ValueError("registry contains an unsupported execution class")
        if not self.allowed_determinism_policies.issubset({"deterministic", "seeded", "nondeterministic"}):
            raise ValueError("registry contains an unsupported determinism policy")

    def register(self, implementation: NodeImplementation) -> None:
        key = (implementation.type_id, implementation.version)
        if key in self._implementations:
            raise ValueError(f"Implementation already registered: {key}")
        self._implementations[key] = implementation

    def resolve(self, node_type: NodeType) -> NodeImplementation:
        key = (node_type.type_id, node_type.version)
        implementation = self._implementations.get(key)
        if implementation is None:
            raise LookupError(f"No registered implementation for {key}")
        if node_type.lifecycle_status != "active":
            raise LookupError(f"Node type is not active: {key} ({node_type.lifecycle_status})")
        if implementation.implementation_ref != node_type.implementation_ref:
            raise ValueError(
                f"Implementation reference mismatch for {key}: "
                f"graph={node_type.implementation_ref!r}, registry={implementation.implementation_ref!r}"
            )
        if node_type.execution_class not in self.allowed_execution_classes:
            raise PermissionError(
                f"Execution class is not permitted by this runtime: {node_type.execution_class}"
            )
        missing_capabilities = set(node_type.required_capabilities) - self.capabilities
        if missing_capabilities:
            raise PermissionError(
                f"Required runtime capabilities are unavailable: {sorted(missing_capabilities)}"
            )
        if node_type.determinism_policy not in self.allowed_determinism_policies:
            raise PermissionError(
                f"Determinism policy is not permitted by this runtime: {node_type.determinism_policy}"
            )
        if node_type.determinism_policy == "nondeterministic" and implementation.cache_scope != "run":
            raise PermissionError(
                "Nondeterministic implementations must use run-scoped caching"
            )
        return implementation


class GraphRuntime:
    """Compiled, snapshot-isolated graph runtime backed by the existing WorkflowEngine."""
    def __init__(self, graph: WorkflowGraph, registry: NodeRegistry,
                 engine: WorkflowEngine | None = None, *, cal_gate: Any = None) -> None:
        self._graph = graph.snapshot()
        self.registry = registry
        self.cal_gate = cal_gate
        self.engine = engine or WorkflowEngine()
        self._compiled_fingerprint = self._graph.fingerprint
        self._base_environments: dict[str, str] = {}
        self._cache_scopes: dict[str, str] = {}
        self._compile()

    def _compile(self) -> None:
        order = self._graph.validate()
        definitions = {
            node_id: self._graph.node_types[
                (self._graph.nodes[node_id].type_id, self._graph.nodes[node_id].type_version)
            ]
            for node_id in order
        }
        implementations = {
            node_id: self.registry.resolve(definitions[node_id]) for node_id in order
        }
        incoming: dict[str, list[Any]] = {node_id: [] for node_id in order}
        external_by_node: dict[str, dict[str, Any]] = {node_id: {} for node_id in order}
        for edge in self._graph.edges:
            incoming[edge.target_node].append(edge)
        for (node_id, port), contract in self._graph.external_input_contracts.items():
            external_by_node[node_id][port] = contract

        for node_id in order:
            node = self._graph.nodes[node_id]
            definition = definitions[node_id]
            implementation = implementations[node_id]
            input_specs = {port.name: port for port in definition.inputs}
            output_specs = {port.name: port for port in definition.outputs}
            edges = tuple(incoming[node_id])
            external_contracts = dict(external_by_node[node_id])

            def invoke(context, *, _node=node, _impl=implementation,
                       _inputs=input_specs, _outputs=output_specs,
                       _edges=edges, _external=external_contracts):
                bound = _thaw_json(_node.input_values)
                supplied_external = context["inputs"].get("external_inputs", {})
                node_external = supplied_external.get(_node.node_id, {})
                if set(node_external) != set(_external):
                    missing = set(_external) - set(node_external)
                    extra = set(node_external) - set(_external)
                    raise ValueError(f"External input mismatch for {_node.node_id}; "
                                     f"missing={sorted(missing)}, extra={sorted(extra)}")
                bound.update(node_external)
                for edge in _edges:
                    source_output = context["upstream"][edge.source_node]
                    if not isinstance(source_output, dict) or edge.source_port not in source_output:
                        raise ValueError(f"Upstream output missing: {edge.source_node}.{edge.source_port}")
                    if _inputs[edge.target_port].cardinality == "many":
                        bound.setdefault(edge.target_port, []).append(source_output[edge.source_port])
                    else:
                        bound[edge.target_port] = source_output[edge.source_port]
                missing = {name for name, spec in _inputs.items() if spec.required and name not in bound}
                unknown = set(bound) - set(_inputs)
                if missing or unknown:
                    raise ValueError(f"Resolved input mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}")
                for name, value in bound.items():
                    _validate_port_value(value, _inputs[name], f"input {name}")
                result = _impl.handler(bound, _thaw_json(_node.config))
                if not isinstance(result, dict) or set(result) != set(_outputs):
                    received = sorted(result) if isinstance(result, dict) else type(result).__name__
                    raise ValueError(f"{_node.node_id}: output keys must be exactly {sorted(_outputs)}; received {received}")
                for name, value in result.items():
                    _validate_port_value(value, _outputs[name], f"output {_node.node_id}.{name}")
                return result

            base_environment = (
                f"{implementation.environment}|implementation:{implementation.implementation_ref}"
                f"|cache_scope:{implementation.cache_scope}"
                f"|graph_contract:{self._compiled_fingerprint}"
            )
            self._base_environments[node_id] = base_environment
            self._cache_scopes[node_id] = implementation.cache_scope
            self.engine.add_task(TaskDef(
                task_id=node_id,
                operation=definition.type_id,
                version=definition.version,
                environment=base_environment,
                static_inputs={
                    "node_config": _thaw_json(node.config),
                    "literal_inputs": _thaw_json(node.input_values),
                    "external_inputs": {},
                },
                handler=invoke,
            ))
        for edge in self._graph.edges:
            self.engine.depends_on(edge.source_node, edge.target_node)

    def run(self, run_id: str, revision_id: str | None = None, *,
            external_inputs: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if self._graph.graph_revision and revision_id != self._graph.graph_revision:
            return self._blocked_result(run_id, revision_id, "GRAPH_REVISION_MISMATCH")
        frozen_external = _freeze_json(external_inputs or {}, "external_inputs")
        supplied = _thaw_json(frozen_external)
        if not isinstance(supplied, dict) or any(not isinstance(values, dict) for values in supplied.values()):
            raise TypeError("external_inputs must map node IDs to input-port objects")
        expected: dict[str, set[str]] = {}
        for node_id, port in self._graph.external_input_contracts:
            expected.setdefault(node_id, set()).add(port)
        if set(supplied) != set(expected):
            raise ValueError(f"External input nodes mismatch; expected={sorted(expected)}, received={sorted(supplied)}")
        for node_id, ports in expected.items():
            if set(supplied[node_id]) != ports:
                raise ValueError(f"External input ports mismatch for {node_id}; expected={sorted(ports)}, received={sorted(supplied[node_id])}")
            specs = {port.name: port for port in self._graph._ports(node_id).inputs}
            for port, value in supplied[node_id].items():
                _validate_port_value(value, specs[port], f"external input {node_id}.{port}")
        policies = {
            node_id: self._graph._ports(node_id).cal_policy
            for node_id in self._graph.nodes
        }
        cal_required = any(policy == "required" for policy in policies.values())
        cal_requested = cal_required or any(policy == "optional" for policy in policies.values())
        if cal_required and self.cal_gate is None:
            return self._blocked_result(run_id, revision_id, "CAL_GATE_REQUIRED")
        if cal_requested and self.cal_gate is not None:
            if not callable(getattr(self.cal_gate, "admit_graph", None)) or not callable(
                getattr(self.cal_gate, "verify_graph", None)
            ):
                return self._blocked_result(run_id, revision_id, "CAL_GRAPH_GATE_PROTOCOL_INVALID")

        for node_id, task in self.engine.tasks.items():
            task.static_inputs["external_inputs"] = {node_id: supplied.get(node_id, {})}
            scope = self._cache_scopes[node_id]
            scope_binding = {
                "run": f"|cache_run:{run_id}",
                "revision": f"|cache_revision:{self._graph.project_id}:{revision_id}",
                "project": f"|cache_project:{self._graph.project_id}",
                "shared": "",
            }[scope]
            task.environment = self._base_environments[node_id] + scope_binding

        binding = {
            "protocol": "tessera.cal-graph-admission/1",
            "run_id": run_id,
            "revision_id": revision_id,
            "graph_id": self._graph.graph_id,
            "project_id": self._graph.project_id,
            "graph_fingerprint": self._compiled_fingerprint,
            "external_inputs_hash": _canonical_hash(supplied),
            "node_policies": policies,
            "implementations": {
                node_id: {
                    "type_id": self._graph.nodes[node_id].type_id,
                    "version": self._graph.nodes[node_id].type_version,
                    "implementation_ref": self._graph._ports(node_id).implementation_ref,
                    "execution_class": self._graph._ports(node_id).execution_class,
                    "determinism_policy": self._graph._ports(node_id).determinism_policy,
                    "required_capabilities": list(self._graph._ports(node_id).required_capabilities),
                    "cache_scope": self._cache_scopes[node_id],
                }
                for node_id in sorted(self._graph.nodes)
            },
        }
        binding_hash = _canonical_hash(binding)
        admission = None
        if cal_requested and self.cal_gate is not None:
            try:
                admission = self.cal_gate.admit_graph(binding=binding, binding_hash=binding_hash)
            except Exception as exc:
                return self._blocked_result(
                    run_id, revision_id, f"CAL_ADMISSION_ERROR:{type(exc).__name__}"
                )
            if not isinstance(admission, Mapping) or not (
                admission.get("status") == "ADMITTED"
                and admission.get("run_id") == run_id
                and admission.get("graph_fingerprint") == self._compiled_fingerprint
                and admission.get("cal_binding_hash") == binding_hash
                and isinstance(admission.get("cal_admission_id"), str)
                and admission.get("cal_admission_id").strip()
            ):
                return self._blocked_result(run_id, revision_id, "CAL_ADMISSION_BINDING_MISMATCH")

        states = self.engine.run(run_id, revision_id=revision_id)
        outputs = {
            node_id: self.engine.tasks[node_id].output
            for node_id in self._graph.nodes
            if self.engine.tasks[node_id].state == "SUCCEEDED"
        }
        try:
            outputs_hash = _canonical_hash(outputs)
        except (TypeError, ValueError):
            outputs_hash = None
        execution = {
            "run_id": run_id,
            "revision_id": revision_id,
            "graph_fingerprint": self._compiled_fingerprint,
            "cal_binding_hash": binding_hash,
            "task_states": states,
            "outputs_hash": outputs_hash,
            "all_tasks_succeeded": all(state == "SUCCEEDED" for state in states.values()),
        }
        verification = None
        cal_valid = not cal_requested
        if cal_requested and self.cal_gate is not None and outputs_hash is not None:
            try:
                # CAL receives the exact output payload as well as its hash. This lets
                # domain adapters close verification over the same graph result.
                verification_execution = {**execution, "outputs": outputs}
                verification = self.cal_gate.verify_graph(
                    admission=dict(admission), binding=binding, execution=verification_execution
                )
            except Exception as exc:
                verification = {"status": "ABSTAIN", "cal_verdict": "ABSTAIN",
                                "reason": f"CAL_VERIFICATION_ERROR:{type(exc).__name__}"}
            cal_valid = isinstance(verification, Mapping) and (
                verification.get("status") == "VERIFIED"
                and verification.get("cal_verdict") == "PASS"
                and verification.get("cal_closure_valid") is True
                and verification.get("cal_ledger_valid") is True
                and verification.get("run_id") == run_id
                and verification.get("graph_fingerprint") == self._compiled_fingerprint
                and verification.get("cal_binding_hash") == binding_hash
                and verification.get("cal_admission_id") == admission.get("cal_admission_id")
                and verification.get("outputs_hash") == outputs_hash
                and execution["all_tasks_succeeded"] is True
            )
        if cal_requested and self.cal_gate is not None and outputs_hash is None:
            verification = {"status": "ABSTAIN", "cal_verdict": "ABSTAIN",
                            "reason": "OUTPUTS_NOT_CANONICAL_JSON"}
        reported_verdict = "NOT_REQUIRED" if not cal_requested else (
            "PASS" if cal_valid else (
                verification.get("cal_verdict")
                if isinstance(verification, Mapping)
                and verification.get("cal_verdict") in {"FAIL", "ABSTAIN"}
                else "ABSTAIN"
            )
        )
        return {
            **execution,
            "outputs": outputs,
            "cal_admission": dict(admission) if isinstance(admission, Mapping) else None,
            "cal_verification": dict(verification) if isinstance(verification, Mapping) else verification,
            "cal_verdict": reported_verdict,
            "release_status": (
                "READY_FOR_ENGINEER_REVIEW"
                if cal_valid and execution["all_tasks_succeeded"] else "BLOCKED"
            ),
            "solver_or_node_execution_started": True,
        }

    def _blocked_result(self, run_id: str, revision_id: str | None, reason: str) -> dict[str, Any]:
        return {
            "run_id": run_id,
            "revision_id": revision_id,
            "graph_fingerprint": self._compiled_fingerprint,
            "task_states": {},
            "outputs": {},
            "cal_verdict": "ABSTAIN",
            "cal_reason": reason,
            "release_status": "BLOCKED",
            "solver_or_node_execution_started": False,
        }


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
