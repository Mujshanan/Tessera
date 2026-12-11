import copy

import pytest
from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger

from tessera_adapters.cal_engine import CALStructuralGate
from tessera_adapters.cal_graph_gate import CALTrussGraphGate
from tessera_core.agent_runtime import (
    AgentRuntime, AgentTask, CallableAgentPlanner, SkillRegistry,
)
from tessera_skills import truss_reconciliation as truss_skill_module
from tessera_skills.truss_reconciliation import TrussReconciliationSkill


def _planner(*, load_n=100_000.0, skill_id=None, extra=None):
    def generate_plan(*, task, available_skills):
        plan = {
            "skill_id": skill_id or TrussReconciliationSkill.skill_id,
            "skill_version": TrussReconciliationSkill.version,
            "inputs": {"load_N": load_n},
        }
        if extra:
            plan.update(extra)
        return plan
    return CallableAgentPlanner(generate_plan)


def _task():
    return AgentTask(
        task_id="TASK-TRUSS-001",
        project_id="PROJECT-TRUSS-001",
        revision_id="REV-001",
        run_id="RUN-TRUSS-001",
        request="Analyze the three-member reference truss under a 100 kN load.",
    )


def _make_runtime(tmp_path, *, authorized=True, planner=None):
    skill = TrussReconciliationSkill()
    skills = SkillRegistry()
    skills.register(skill)

    principal = "tessera-structural-agent"
    grants = {}
    if authorized:
        grants[principal] = AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"structural.reconcile"}),
            scopes=frozenset({"execute"}),
        )

    def cal_gate_factory(task, selected_skill, inputs, graph):
        context = selected_skill.cal_context(inputs)
        structural_gate = CALStructuralGate(
            tmp_path / f"{task.run_id}-cal.sqlite",
            authorization_service=AuthorizationService(grants),
            principal_id=principal,
        )
        return CALTrussGraphGate(
            structural_gate=structural_gate,
            project_id=task.project_id,
            revision_id=task.revision_id,
            model=context["model"],
            model_fingerprint=context["model_fingerprint"],
            load_case=context["load_case"],
            tolerances=context["tolerances"],
        )

    return AgentRuntime(
        agent_id="tessera.structural-agent",
        planner=planner or _planner(),
        skills=skills,
        node_registry=skill.make_node_registry(),
        cal_gate_factory=cal_gate_factory,
    )


def test_single_agent_executes_canonical_graph_and_closes_real_cal_run(tmp_path):
    result = _make_runtime(tmp_path).run(_task())
    print("AGENT_PASS_DIAGNOSTIC", result["execution"])

    assert result["status"] == "READY_FOR_ENGINEER_REVIEW", result
    assert result["cal_verdict"] == "PASS"
    assert result["human_approval_required"] is True
    assert result["engineering_release"] is False
    assert result["execution"]["solver_or_node_execution_started"] is True
    assert result["execution"]["cal_verification"]["status"] == "VERIFIED"
    assert result["execution"]["cal_verification"]["cal_ledger_valid"] is True
    assert result["execution"]["cal_verification"]["cal_closure_valid"] is True
    output = result["execution"]["outputs"]["truss_reconciliation"]["result"]
    assert output["passed"] is True
    assert output["max_displacement_error_m"] <= 1e-10

    ledger_path = tmp_path / "RUN-TRUSS-001-cal.sqlite"
    with EvidenceLedger(ledger_path) as ledger:
        events = ledger.replay()
        integrity = ledger.verify()
    assert integrity.valid
    assert [event.event_type for event in events].count("cal.external.admitted") == 1
    assert [event.event_type for event in events].count("cal.external.verified") == 1
    verified = [event for event in events if event.event_type == "cal.external.verified"]
    assert verified[0].payload["verdict"] == "PASS"


def test_cal_admission_denial_blocks_solver_dispatch(tmp_path, monkeypatch):
    calls = []
    original = truss_skill_module.compare_solvers

    def counted_solver(model, load_n):
        calls.append((model, load_n))
        return original(model, load_n)

    monkeypatch.setattr(truss_skill_module, "compare_solvers", counted_solver)
    result = _make_runtime(tmp_path, authorized=False).run(_task())

    assert result["status"] == "BLOCKED"
    assert result["cal_verdict"] == "ABSTAIN"
    assert result["execution"]["solver_or_node_execution_started"] is False
    assert calls == []

    ledger_path = tmp_path / "RUN-TRUSS-001-cal.sqlite"
    with EvidenceLedger(ledger_path) as ledger:
        events = ledger.replay()
        integrity = ledger.verify()
    assert integrity.valid
    assert any(event.event_type == "cal.authorization" for event in events)
    assert not any(event.event_type == "cal.external.admitted" for event in events)


def test_cal_fail_verdict_is_preserved_and_blocks_release(tmp_path, monkeypatch):
    original = truss_skill_module.compare_solvers

    def corrupted_solver(model, load_n):
        result = copy.deepcopy(original(model, load_n))
        result["opensees"]["axial_forces"][1] += 1000.0
        return result

    monkeypatch.setattr(truss_skill_module, "compare_solvers", corrupted_solver)
    result = _make_runtime(tmp_path).run(_task())
    print("AGENT_FAIL_DIAGNOSTIC", result["execution"])

    assert result["status"] == "BLOCKED"
    assert result["cal_verdict"] == "FAIL", result
    assert result["human_approval_required"] is True
    assert result["engineering_release"] is False
    assert result["execution"]["cal_verification"]["cal_verdict"] == "FAIL"

    ledger_path = tmp_path / "RUN-TRUSS-001-cal.sqlite"
    with EvidenceLedger(ledger_path) as ledger:
        events = ledger.replay()
        integrity = ledger.verify()
    assert integrity.valid
    verified = [event for event in events if event.event_type == "cal.external.verified"]
    assert len(verified) == 1
    assert verified[0].payload["verdict"] == "FAIL"


def test_unknown_skill_is_rejected_before_cal_gate_or_execution(tmp_path):
    result_runtime = _make_runtime(
        tmp_path, planner=_planner(skill_id="unregistered.skill")
    )
    with pytest.raises(LookupError, match="not installed or allowed"):
        result_runtime.run(_task())
    assert not list(tmp_path.glob("*-cal.sqlite"))


@pytest.mark.parametrize("load_n", [True, 0.0, -1.0, float("nan"), float("inf")])
def test_skill_rejects_invalid_load_before_execution(tmp_path, load_n):
    runtime = _make_runtime(tmp_path, planner=_planner(load_n=load_n))
    with pytest.raises((TypeError, ValueError)):
        runtime.run(_task())
    assert not list(tmp_path.glob("*-cal.sqlite"))


def test_model_plan_cannot_supply_arbitrary_adapter_or_extra_fields(tmp_path):
    runtime = _make_runtime(
        tmp_path, planner=_planner(extra={"adapter_ref": "attacker.module:run"})
    )
    with pytest.raises(ValueError, match="exactly skill_id"):
        runtime.run(_task())
    assert not list(tmp_path.glob("*-cal.sqlite"))
