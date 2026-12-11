"""Provider-neutral, allowlisted AI-agent runtime for Tessera.

The model proposes a skill and typed inputs. It cannot supply executable code,
adapter references, or CAL decisions. All execution is delegated to the canonical
GraphRuntime and its host-configured CAL gate.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import hashlib
import json
from typing import Any, Protocol

from tessera_core.graph_contract import WorkflowGraph
from tessera_core.graph_runtime import GraphRuntime, NodeRegistry


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )


@dataclass(frozen=True, slots=True)
class AgentTask:
    task_id: str
    project_id: str
    revision_id: str
    run_id: str
    request: str

    def __post_init__(self) -> None:
        for name in ("task_id", "project_id", "revision_id", "run_id", "request"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")


class AgentPlanner(Protocol):
    """A model/provider adapter that returns a constrained skill-selection plan."""

    def plan(
        self, *, task: AgentTask, available_skills: tuple[dict[str, str], ...]
    ) -> Mapping[str, Any]: ...


class CallableAgentPlanner:
    """Adapt any model SDK/client callable without coupling Tessera to one vendor."""

    def __init__(self, generate_plan: Callable[..., Mapping[str, Any]]) -> None:
        if not callable(generate_plan):
            raise TypeError("generate_plan must be callable")
        self._generate_plan = generate_plan

    def plan(
        self, *, task: AgentTask, available_skills: tuple[dict[str, str], ...]
    ) -> Mapping[str, Any]:
        return self._generate_plan(task=task, available_skills=available_skills)


class AgentSkill(Protocol):
    skill_id: str
    version: str
    description: str

    def validate_inputs(self, inputs: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def build_graph(self, task: AgentTask, inputs: Mapping[str, Any]) -> WorkflowGraph: ...


class SkillRegistry:
    """Host-owned allowlist of installed engineering skills."""

    def __init__(self) -> None:
        self._skills: dict[tuple[str, str], AgentSkill] = {}

    def register(self, skill: AgentSkill) -> None:
        for name in ("skill_id", "version", "description"):
            value = getattr(skill, name, None)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Skill {name} must be a non-empty string")
        key = (skill.skill_id, skill.version)
        if key in self._skills:
            raise ValueError(f"Skill already registered: {key}")
        if not callable(getattr(skill, "validate_inputs", None)) or not callable(
            getattr(skill, "build_graph", None)
        ):
            raise TypeError("Skill must implement validate_inputs and build_graph")
        self._skills[key] = skill

    def resolve(self, skill_id: str, version: str) -> AgentSkill:
        skill = self._skills.get((skill_id, version))
        if skill is None:
            raise LookupError(f"Skill is not installed or allowed: {skill_id}@{version}")
        return skill

    def catalog(self) -> tuple[dict[str, str], ...]:
        return tuple(
            {
                "skill_id": skill.skill_id,
                "version": skill.version,
                "description": skill.description,
            }
            for _, skill in sorted(self._skills.items())
        )


class AgentRuntime:
    """Execute one model-planned task through installed skills and canonical GraphRuntime."""

    def __init__(
        self,
        *,
        agent_id: str,
        planner: AgentPlanner,
        skills: SkillRegistry,
        node_registry: NodeRegistry,
        cal_gate_factory: Callable[
            [AgentTask, AgentSkill, Mapping[str, Any], WorkflowGraph], Any
        ] | None = None,
    ) -> None:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("agent_id must be non-empty")
        self.agent_id = agent_id
        self.planner = planner
        self.skills = skills
        self.node_registry = node_registry
        self.cal_gate_factory = cal_gate_factory

    def run(self, task: AgentTask) -> dict[str, Any]:
        if not isinstance(task, AgentTask):
            raise TypeError("task must be an AgentTask")

        raw_plan = self.planner.plan(
            task=task, available_skills=self.skills.catalog()
        )
        if not isinstance(raw_plan, Mapping):
            raise TypeError("Agent planner must return a JSON object")
        if set(raw_plan) != {"skill_id", "skill_version", "inputs"}:
            raise ValueError(
                "Agent plan must contain exactly skill_id, skill_version and inputs"
            )
        # Round-trip through canonical JSON: model output is untrusted data, not code.
        plan = json.loads(_canonical_json(dict(raw_plan)))
        if not isinstance(plan["skill_id"], str) or not isinstance(plan["skill_version"], str):
            raise TypeError("Agent plan skill identity must be strings")
        if not isinstance(plan["inputs"], dict):
            raise TypeError("Agent plan inputs must be a JSON object")

        skill = self.skills.resolve(plan["skill_id"], plan["skill_version"])
        validated_inputs = skill.validate_inputs(plan["inputs"])
        if not isinstance(validated_inputs, Mapping):
            raise TypeError("Skill input validator must return a mapping")
        inputs = json.loads(_canonical_json(dict(validated_inputs)))
        graph = skill.build_graph(task, inputs)
        if not isinstance(graph, WorkflowGraph):
            raise TypeError("Skill must build a canonical WorkflowGraph")
        if graph.project_id != task.project_id or graph.graph_revision != task.revision_id:
            raise ValueError("Skill graph project/revision does not match the agent task")

        plan_fingerprint = hashlib.sha256(
            _canonical_json({
                "agent_id": self.agent_id,
                "task_id": task.task_id,
                "project_id": task.project_id,
                "revision_id": task.revision_id,
                "run_id": task.run_id,
                "skill_id": skill.skill_id,
                "skill_version": skill.version,
                "inputs": inputs,
            }).encode("utf-8")
        ).hexdigest()

        cal_gate = None
        gate_error = None
        if self.cal_gate_factory is not None:
            try:
                cal_gate = self.cal_gate_factory(task, skill, inputs, graph)
            except Exception as exc:
                # Gate construction failure is fail-closed. The canonical runtime
                # still returns its standard blocked result without executing nodes.
                gate_error = f"CAL_GATE_CONSTRUCTION_FAILED:{type(exc).__name__}"

        try:
            execution = GraphRuntime(
                graph, self.node_registry, cal_gate=cal_gate
            ).run(task.run_id, revision_id=task.revision_id)
            if gate_error is not None:
                execution["cal_reason"] = gate_error
        finally:
            close = getattr(cal_gate, "close", None)
            if callable(close):
                close()

        return {
            "agent_id": self.agent_id,
            "task_id": task.task_id,
            "project_id": task.project_id,
            "revision_id": task.revision_id,
            "run_id": task.run_id,
            "skill_id": skill.skill_id,
            "skill_version": skill.version,
            "plan_fingerprint": plan_fingerprint,
            "status": execution["release_status"],
            "cal_verdict": execution["cal_verdict"],
            "human_approval_required": True,
            "engineering_release": False,
            "execution": execution,
        }
