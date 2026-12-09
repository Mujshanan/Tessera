import json

import pytest

from tessera_core.parameters import (
    ParameterRegistry, ParameterSpec, regenerate_rectangular_member,
)
from tessera_core.peg import PEGObject, ProjectEngineeringGraph
from tessera_core.workflow import ExecutionLedger, TaskDef, WorkflowEngine


def make_registry():
    return ParameterRegistry([
        ParameterSpec("width_m", "length", "m", minimum=0.05, maximum=2.0),
        ParameterSpec("depth_m", "length", "m", minimum=0.05, maximum=2.0),
        ParameterSpec("length_m", "length", "m", minimum=0.1, maximum=30.0),
    ])


def test_parameter_snapshots_are_deterministic_and_geometry_regenerates():
    registry = make_registry()
    a = registry.snapshot({"width_m": 0.30, "depth_m": 0.30, "length_m": 3.0})
    b = registry.snapshot({"width_m": 0.35, "depth_m": 0.30, "length_m": 3.0})
    assert a.fingerprint != b.fingerprint
    assert regenerate_rectangular_member(a)["gross_volume_m3"] == pytest.approx(0.27)
    assert regenerate_rectangular_member(b)["gross_volume_m3"] == pytest.approx(0.315)
    assert registry.convert(300, "length", "mm", "m") == pytest.approx(0.3)


@pytest.mark.parametrize("bad", [
    {"width_m": float("nan"), "depth_m": 0.3, "length_m": 3.0},
    {"width_m": 3.0, "depth_m": 0.3, "length_m": 3.0},
    {"width_m": 0.3, "depth_m": 0.3},
    {"width_m": 0.3, "depth_m": 0.3, "length_m": 3.0, "extra": 1},
])
def test_parameter_registry_rejects_invalid_values(bad):
    with pytest.raises((ValueError, TypeError)):
        make_registry().snapshot(bad)


def test_peg_invalidates_only_descendants_and_rejects_cycles():
    peg = ProjectEngineeringGraph()
    for obj_id, kind in [
        ("PARAM", "PARAMETER_SET"), ("GEOM", "GEOMETRY"),
        ("ANALYSIS", "TASK"), ("RESULT", "RESULT"),
        ("REPORT", "DOCUMENT"), ("BEAM", "DOCUMENT"),
    ]:
        peg.add_object(PEGObject(obj_id, kind, "P1", "R1", "1", {}))
    for a, b, relation in [
        ("PARAM", "GEOM", "DERIVED_FROM"),
        ("GEOM", "ANALYSIS", "CONSUMES"),
        ("ANALYSIS", "RESULT", "PRODUCES"),
        ("RESULT", "REPORT", "DOCUMENTS"),
    ]:
        peg.link(a, b, relation)
    peg.link("BEAM", "REPORT", "REFERENCES")
    affected = peg.invalidate_descendants("PARAM")
    assert affected == ["ANALYSIS", "GEOM", "REPORT", "RESULT"]
    assert peg.objects["BEAM"].status == "CURRENT"
    with pytest.raises(ValueError, match="cycle"):
        peg.link("REPORT", "PARAM", "DEPENDS_ON")


def test_workflow_engine_caches_and_invalidates_by_upstream_fingerprint():
    calls = {"input": 0, "geometry": 0, "analysis": 0, "report": 0, "beam": 0}

    def handler(name, fn):
        def run(ctx):
            calls[name] += 1
            return fn(ctx)
        return run

    wf = WorkflowEngine()
    wf.add_task(TaskDef("PARAM", "parameter_snapshot", "1", "py", {"width": 0.30},
                        handler("input", lambda c: c["inputs"])))
    wf.add_task(TaskDef("GEOM", "geometry", "1", "py", {},
                        handler("geometry", lambda c: {
                            "volume": c["upstream"]["PARAM"]["width"] * 0.9
                        })))
    wf.add_task(TaskDef("ANALYSIS", "analysis", "1", "solver", {},
                        handler("analysis", lambda c: {
                            "value": c["upstream"]["GEOM"]["volume"]
                        })))
    wf.add_task(TaskDef("REPORT", "report", "1", "report", {},
                        handler("report", lambda c: c["upstream"]["ANALYSIS"])))
    wf.add_task(TaskDef("BEAM", "beam", "1", "report", {"beam": "B1"},
                        handler("beam", lambda c: {"status": "unchanged"})))
    for a, b in [("PARAM", "GEOM"), ("GEOM", "ANALYSIS"), ("ANALYSIS", "REPORT")]:
        wf.depends_on(a, b)

    assert all(v == "SUCCEEDED" for v in wf.run("R1").values())
    first = dict(calls)
    assert all(v == "SUCCEEDED" for v in wf.run("R2").values())
    assert calls == first
    wf.tasks["PARAM"].static_inputs = {"width": 0.35}
    assert all(v == "SUCCEEDED" for v in wf.run("R3").values())
    assert calls["geometry"] == first["geometry"] + 1
    assert calls["analysis"] == first["analysis"] + 1
    assert calls["report"] == first["report"] + 1
    assert calls["beam"] == first["beam"]



def test_peg_snapshot_round_trip_preserves_semantics_not_runtime_status():
    peg = ProjectEngineeringGraph()
    peg.add_object(PEGObject("P", "PARAMETER_SET", "PROJECT", "REV-1", "1", {"width": 0.3}))
    peg.add_object(PEGObject("G", "GEOMETRY", "PROJECT", "REV-1", "1", {"area": 0.09}))
    peg.link("P", "G", "DERIVED_FROM")
    peg.invalidate_descendants("P")

    snapshot = peg.to_snapshot()
    assert "status" not in snapshot["objects"]["G"]
    rebuilt = ProjectEngineeringGraph.from_snapshot(snapshot, revision_id="REV-2")
    assert rebuilt.objects["P"].revision_id == "REV-2"
    assert rebuilt.objects["G"].status == "CURRENT"
    assert rebuilt.objects["G"].payload == {"area": 0.09}
    assert rebuilt.typed_edges() == [("P", "G", "DERIVED_FROM")]
    assert rebuilt.to_snapshot() == snapshot


def test_workflow_ledger_records_revision_identity_without_polluting_cache():
    calls = {"count": 0}

    def handler(_context):
        calls["count"] += 1
        return {"result": 42}

    ledger = ExecutionLedger()
    workflow = WorkflowEngine(ledger=ledger)
    workflow.add_task(TaskDef("TASK", "deterministic", "1", "test-env", {}, handler))

    assert workflow.run("RUN-1", revision_id="REV-1")["TASK"] == "SUCCEEDED"
    assert workflow.run("RUN-2", revision_id="REV-2")["TASK"] == "SUCCEEDED"
    assert calls["count"] == 1

    events = ledger.db.execute(
        "SELECT run_id,event_json FROM task_events ORDER BY event_id"
    ).fetchall()
    recorded = [(run_id, json.loads(event_json)["details"]["revision_id"])
                for run_id, event_json in events]
    assert recorded == [
        ("RUN-1", "REV-1"), ("RUN-1", "REV-1"), ("RUN-2", "REV-2")
    ]
