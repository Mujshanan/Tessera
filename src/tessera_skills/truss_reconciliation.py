"""First bounded engineering skill: 2D three-member truss reconciliation."""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from tessera_adapters.opensees_truss import compare_solvers
from tessera_core.assurance import stable_digest
from tessera_core.graph_contract import NodeInstance, NodeType, PortSpec, WorkflowGraph
from tessera_core.graph_runtime import NodeImplementation, NodeRegistry
from tessera_core.production import CAL_RULESET, build_truss_model, make_truss_snapshot

SKILL_ID = "structural.truss.reconcile"
SKILL_VERSION = "0.1.0"
NODE_TYPE_ID = "structural.truss.compare_solvers"
NODE_VERSION = "0.1.0"
IMPLEMENTATION_REF = "tessera_adapters.opensees_truss.compare_solvers@3.8.0.0"
NODE_ID = "truss_reconciliation"


def _graph_safe_model(model: Mapping[str, Any]) -> dict[str, Any]:
    """Convert integer structural identifiers to JSON object keys for graph snapshots."""
    return {
        "nodes": {str(key): [float(value[0]), float(value[1])]
                  for key, value in model["nodes"].items()},
        "members": [
            {
                "id": int(member["id"]),
                "i": str(member["i"]),
                "j": str(member["j"]),
                "area": float(member["area"]),
            }
            for member in model["members"]
        ],
        "E": float(model["E"]),
        "supports": {str(key): [int(value[0]), int(value[1])]
                     for key, value in model["supports"].items()},
        "load_node": str(model["load_node"]),
    }


def _solver_model(model: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "nodes": {int(key): tuple(value) for key, value in model["nodes"].items()},
        "members": [
            {**member, "i": int(member["i"]), "j": int(member["j"])}
            for member in model["members"]
        ],
        "E": model["E"],
        "supports": {int(key): tuple(value) for key, value in model["supports"].items()},
        "load_node": int(model["load_node"]),
    }


def _json_safe(value: Any) -> Any:
    """Normalize NumPy scalars and mappings before graph hashing/CAL submission."""
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    # NumPy scalar types expose item(); convert them to native JSON scalar types.
    if type(value).__module__.startswith("numpy") and callable(getattr(value, "item", None)):
        return _json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Solver output contains a non-finite number")
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"Unsupported solver output type: {type(value).__name__}")


def _run_truss_adapter(inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    model = _solver_model(inputs["model"])
    return {"result": _json_safe(compare_solvers(model, float(inputs["load_N"])))}


class TrussReconciliationSkill:
    skill_id = SKILL_ID
    version = SKILL_VERSION
    description = (
        "Run the bounded 2D three-member steel-truss benchmark using OpenSeesPy "
        "and an independent direct-stiffness reference, then submit both results to CAL."
    )

    def validate_inputs(self, inputs: Mapping[str, Any]) -> Mapping[str, Any]:
        if not isinstance(inputs, Mapping):
            raise TypeError("Skill inputs must be a mapping")
        unknown = set(inputs) - {"load_N"}
        if unknown:
            raise ValueError(f"Unsupported skill inputs: {sorted(unknown)}")
        load_n = inputs.get("load_N", 100_000.0)
        if isinstance(load_n, bool) or not isinstance(load_n, (int, float)):
            raise TypeError("load_N must be a number")
        if not math.isfinite(load_n) or load_n <= 0:
            raise ValueError("load_N must be positive and finite")
        return {"load_N": float(load_n)}

    @staticmethod
    def _context(inputs: Mapping[str, Any]) -> dict[str, Any]:
        snapshot = make_truss_snapshot(load_N=inputs["load_N"])
        structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
        load_case = snapshot["objects"]["LOAD-CASE-01"]["payload"]
        model = build_truss_model(structure)
        tolerances = {
            "displacement_m": CAL_RULESET["displacement_tolerance_m"],
            "reaction_N": CAL_RULESET["reaction_tolerance_N"],
            "axial_force_N": CAL_RULESET["axial_force_tolerance_N"],
        }
        return {
            "model": model,
            "model_fingerprint": stable_digest(model),
            "load_case": load_case,
            "tolerances": tolerances,
        }

    def cal_context(self, inputs: Mapping[str, Any]) -> dict[str, Any]:
        """Return host-only CAL context; it is never supplied by the model planner."""
        return self._context(inputs)

    def build_graph(self, task: Any, inputs: Mapping[str, Any]) -> WorkflowGraph:
        context = self._context(inputs)
        graph = WorkflowGraph(
            graph_id=f"{task.task_id}-graph",
            project_id=task.project_id,
            graph_revision=task.revision_id,
            source={
                "agent_id": "tessera.structural-agent",
                "skill_id": self.skill_id,
                "skill_version": self.version,
            },
        )
        graph.register_type(NodeType(
            type_id=NODE_TYPE_ID,
            version=NODE_VERSION,
            implementation_ref=IMPLEMENTATION_REF,
            inputs=(
                PortSpec("model", "object", domain="structural"),
                PortSpec("load_N", "number", unit="N", domain="structural"),
            ),
            outputs=(PortSpec("result", "object", domain="structural"),),
            execution_class="solver",
            determinism_policy="deterministic",
            required_capabilities=("solver.openseespy",),
            cal_policy="required",
            display_name="OpenSeesPy + direct-stiffness reconciliation",
            description="Numerically compare the solver with an independent reference.",
            category="structural-analysis",
        ))
        graph.add_node(NodeInstance(
            node_id=NODE_ID,
            type_id=NODE_TYPE_ID,
            type_version=NODE_VERSION,
            input_values={
                "model": _graph_safe_model(context["model"]),
                "load_N": inputs["load_N"],
            },
        ))
        return graph

    @staticmethod
    def make_node_registry() -> NodeRegistry:
        registry = NodeRegistry(
            capabilities=("solver.openseespy",),
            allowed_execution_classes=("solver",),
            allowed_determinism_policies=("deterministic",),
        )
        registry.register(NodeImplementation(
            type_id=NODE_TYPE_ID,
            version=NODE_VERSION,
            implementation_ref=IMPLEMENTATION_REF,
            environment="python>=3.12|openseespy==3.8.0.0|numpy-direct-stiffness",
            handler=_run_truss_adapter,
            cache_scope="run",
        ))
        return registry
