"""Product acceptance test for the Liberation Stack's first vertical slice.

This exercises the existing versioned Tessera production workflow rather than
introducing a second solver or a parallel project schema.
"""
from copy import deepcopy

from tessera_core.production import TrussProductionWorkflow, make_truss_snapshot
from tessera_core.versioning import ProjectVersionStore, snapshot_fingerprint


def test_design_change_propagates_through_analysis_cal_evidence_and_report():
    store = ProjectVersionStore()
    try:
        project_id = "LIBERATION-STACK-ACCEPTANCE-001"
        initial = make_truss_snapshot()
        revision_1 = store.create_project(
            project_id,
            initial,
            author="acceptance-test",
            message="Initial canonical truss inputs",
        )
        workflow = TrussProductionWorkflow(store, project_id)

        first = workflow.run(revision_1, "LIBERATION-RUN-001")
        assert first["report"] is not None
        assert all(state == "SUCCEEDED" for state in first["task_states"].values())
        assert first["report"]["revision_id"] == revision_1
        assert first["report"]["verification_status"] == "VERIFICATION_PASSED"
        assert first["report"]["approval_status"] == "AWAITING_ENGINEER"
        assert first["report"]["release_status"] == "READY_FOR_ENGINEER_REVIEW"
        assert first["report"]["evidence_status"] == "EVIDENCE_VALID"

        counts_after_first = dict(first["call_counts"])

        # Change one canonical engineering input: member section area.
        revised = deepcopy(initial)
        revised["objects"]["TRUSS-STRUCTURE"]["payload"]["area_m2"] *= 1.2
        assert snapshot_fingerprint(revised) != snapshot_fingerprint(initial)

        revision_2 = store.commit_snapshot(
            project_id,
            revised,
            expected_head_revision_id=revision_1,
            author="acceptance-test",
            message="Increase truss member area by 20 percent",
        )
        diff = store.compare_revisions(revision_1, revision_2)
        assert [item["object_id"] for item in diff["modified"]] == ["TRUSS-STRUCTURE"]

        second = workflow.run(revision_2, "LIBERATION-RUN-002")
        assert second["report"] is not None
        assert all(state == "SUCCEEDED" for state in second["task_states"].values())
        assert second["report"]["revision_id"] == revision_2
        assert second["report"]["approval_status"] == "AWAITING_ENGINEER"
        assert second["report"]["evidence_status"] == "EVIDENCE_VALID"

        # A geometry/section change must invalidate the model and all dependent
        # calculations, reconciliation, evidence and report artifacts.
        for task in ("model", "solver", "reference", "quantities", "cal", "evidence", "report"):
            assert second["call_counts"][task] == counts_after_first[task] + 1

        assert store.branch_head(project_id)["revision_id"] == revision_2
        history = store.history(project_id)
        assert [item["revision_id"] for item in history] == [revision_2, revision_1]
    finally:
        store.close()
