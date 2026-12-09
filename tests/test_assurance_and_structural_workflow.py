import copy

import pytest

from tessera_adapters.opensees_truss import direct_stiffness, run_opensees
from tessera_core.assurance import (
    create_evidence_record, make_audit_event, verify_audit_chain,
    stable_digest, verify_evidence_record, verify_structural_results,
)
from tessera_core.workflow import TaskDef, WorkflowEngine


def truss_model():
    return {
        "nodes": {1: (0.0, 0.0), 2: (4.0, 0.0), 3: (2.0, 3.0)},
        "members": [
            {"id": 1, "i": 1, "j": 2, "area": 0.001},
            {"id": 2, "i": 1, "j": 3, "area": 0.001},
            {"id": 3, "i": 2, "j": 3, "area": 0.001},
        ],
        "E": 200e9, "supports": {1: (1, 1), 2: (0, 1)}, "load_node": 3,
    }


def test_cal_reconciliation_evidence_and_audit_tamper_detection():
    model = truss_model()
    solver = run_opensees(model, 100_000.0)
    reference = direct_stiffness(model, 100_000.0)
    check = verify_structural_results(solver, reference)
    assert check["status"] == "VERIFICATION_PASSED"

    record = create_evidence_record(
        project_id="TEST-PROJECT", revision_id="R1",
        model_fingerprint="model-fingerprint",
        solver_identity={"name": "OpenSeesPy", "version": "3.8.0.0"},
        verification=check, run_id="RUN-001",
    )
    assert verify_evidence_record(record)
    tampered = copy.deepcopy(record)
    tampered["revision_id"] = "R2"
    assert not verify_evidence_record(tampered)

    events = []
    previous = "GENESIS"
    for sequence, name in enumerate(["MODEL_ACCEPTED", "ANALYSIS_COMPLETED"], start=1):
        event = make_audit_event(sequence, name, previous)
        events.append(event)
        previous = event["event_hash"]
    assert verify_audit_chain(events)
    events[0]["event"] = "MODEL_CHANGED"
    assert not verify_audit_chain(events)


def test_cal_rejects_numerically_divergent_result():
    model = truss_model()
    solver = run_opensees(model, 100_000.0)
    reference = direct_stiffness(model, 100_000.0)
    altered = copy.deepcopy(reference)
    altered["displacements"][3] = (
        altered["displacements"][3][0],
        altered["displacements"][3][1] + 1e-3,
    )
    check = verify_structural_results(solver, altered)
    assert check["status"] == "VERIFICATION_FAILED"


def test_end_to_end_workflow_revision_and_fail_closed_gate():
    calls = {"solver": 0, "reference": 0, "cal": 0, "evidence": 0, "report": 0, "unrelated": 0}
    model = truss_model()

    def count(name, fn):
        def wrapped(ctx):
            calls[name] += 1
            return fn(ctx)
        return wrapped

    wf = WorkflowEngine()
    wf.add_task(TaskDef("INPUT", "input_snapshot", "1", "python", {
        "model": model, "load_N": 100_000.0, "revision": "R1"
    }, lambda ctx: ctx["inputs"]))
    wf.add_task(TaskDef("SOLVER", "opensees_truss", "0.1", "openseespy-3.8", {},
        count("solver", lambda ctx: run_opensees(
            ctx["upstream"]["INPUT"]["model"], ctx["upstream"]["INPUT"]["load_N"]
        ))))
    wf.add_task(TaskDef("REFERENCE", "direct_stiffness", "0.1", "numpy", {},
        count("reference", lambda ctx: direct_stiffness(
            ctx["upstream"]["INPUT"]["model"], ctx["upstream"]["INPUT"]["load_N"]
        ))))
    wf.add_task(TaskDef("CAL", "independent_reconciliation", "0.1", "cal-rules-0.1", {},
        count("cal", lambda ctx: verify_structural_results(
            ctx["upstream"]["SOLVER"], ctx["upstream"]["REFERENCE"]
        ))))
    wf.add_task(TaskDef("EVIDENCE", "evidence_record", "0.1", "cal-core-0.1", {},
        count("evidence", lambda ctx: create_evidence_record(
            project_id="P1",
            revision_id=ctx["upstream"]["INPUT"]["revision"],
            model_fingerprint=stable_digest(ctx["upstream"]["INPUT"]["model"]),
            solver_identity={"name": "OpenSeesPy", "version": "3.8.0.0"},
            verification=ctx["upstream"]["CAL"], run_id="RUN",
        ))))
    wf.add_task(TaskDef("REPORT", "review_report", "0.1", "report", {},
        count("report", lambda ctx: {
            "release_status": "READY_FOR_ENGINEER_REVIEW",
            "verification": ctx["upstream"]["CAL"]["status"],
            "evidence_valid": verify_evidence_record(ctx["upstream"]["EVIDENCE"]),
        })))
    wf.add_task(TaskDef("UNRELATED", "beam_schedule", "1", "report", {},
        count("unrelated", lambda ctx: {"status": "CURRENT"})))
    for upstream, downstream in [
        ("INPUT", "SOLVER"), ("INPUT", "REFERENCE"),
        ("SOLVER", "CAL"), ("REFERENCE", "CAL"),
        ("CAL", "EVIDENCE"), ("INPUT", "EVIDENCE"), ("CAL", "REPORT"), ("EVIDENCE", "REPORT"),
    ]:
        wf.depends_on(upstream, downstream)

    first = wf.run("RUN-1")
    if not all(state == "SUCCEEDED" for state in first.values()):
        print("FIRST_STATES", first)
        print("LEDGER_EVENTS", wf.ledger.db.execute("SELECT task_id, state, event_json FROM task_events").fetchall())
    assert all(state == "SUCCEEDED" for state in first.values()), first
    report = wf.tasks["REPORT"].output
    assert report["release_status"] == "READY_FOR_ENGINEER_REVIEW"
    assert report["verification"] == "VERIFICATION_PASSED"
    assert report["evidence_valid"] is True
    first_counts = dict(calls)

    second = wf.run("RUN-2")
    assert all(state == "SUCCEEDED" for state in second.values())
    assert calls == first_counts

    wf.tasks["INPUT"].static_inputs = {
        "model": model, "load_N": 125_000.0, "revision": "R2"
    }
    third = wf.run("RUN-3")
    assert all(state == "SUCCEEDED" for state in third.values())
    for name in ("solver", "reference", "cal", "evidence", "report"):
        assert calls[name] == first_counts[name] + 1
    assert calls["unrelated"] == first_counts["unrelated"]

    bad_model = truss_model()
    bad_model["members"][0]["area"] = 0.0
    wf.tasks["INPUT"].static_inputs = {
        "model": bad_model, "load_N": 100_000.0, "revision": "R3"
    }
    invalid = wf.run("RUN-INVALID")
    assert invalid["SOLVER"] == "FAILED"
    assert invalid["REFERENCE"] == "FAILED"
    assert invalid["CAL"] == "BLOCKED"
    assert invalid["EVIDENCE"] == "BLOCKED"
    assert invalid["REPORT"] == "BLOCKED"
