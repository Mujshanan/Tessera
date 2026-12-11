"""CALGraphGate adapter for Tessera's first truss-reconciliation skill.

This adapter maps the canonical graph admission/verification contract onto the
existing process-isolated CALStructuralGate. Graph identity is incorporated into
the CAL model fingerprint at admission, and the exact graph output hash plus
execution identity are included in CAL's result-payload hash at verification.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
from typing import Any

from tessera_core.assurance import stable_digest


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CALTrussGraphGate:
    """Bind one truss graph run to one durable CAL admission and closure."""

    def __init__(
        self,
        *,
        structural_gate: Any,
        project_id: str,
        revision_id: str,
        model: Mapping[str, Any],
        model_fingerprint: str,
        load_case: Mapping[str, Any],
        tolerances: Mapping[str, float],
        node_id: str = "truss_reconciliation",
    ) -> None:
        self.structural_gate = structural_gate
        self.project_id = project_id
        self.revision_id = revision_id
        self.model = dict(model)
        self.model_fingerprint = model_fingerprint
        self.load_case = dict(load_case)
        self.tolerances = dict(tolerances)
        self.node_id = node_id
        self._admissions: dict[str, dict[str, Any]] = {}

    def admit_graph(
        self, *, binding: Mapping[str, Any], binding_hash: str
    ) -> Mapping[str, Any]:
        if (
            binding.get("project_id") != self.project_id
            or binding.get("revision_id") != self.revision_id
            or not isinstance(binding.get("run_id"), str)
            or not isinstance(binding.get("graph_fingerprint"), str)
        ):
            return {"status": "ABSTAIN", "reason": "GRAPH_BINDING_CONTEXT_MISMATCH"}

        # The CAL admission's model fingerprint now binds the complete graph
        # admission identity, not only the structural geometry.
        bound_fingerprint = stable_digest({
            "structural_model_fingerprint": self.model_fingerprint,
            "graph_binding": dict(binding),
            "graph_binding_hash": binding_hash,
        })
        underlying = self.structural_gate.admit(
            project_id=self.project_id,
            revision_id=self.revision_id,
            run_id=binding["run_id"],
            model_fingerprint=bound_fingerprint,
            model=self.model,
            load_case=self.load_case,
            tolerances=self.tolerances,
        )
        if underlying.get("status") != "ADMITTED":
            return {
                "status": "ABSTAIN",
                "reason": underlying.get("cal_reason", "CAL_ADMISSION_REJECTED"),
                "cal_verdict": underlying.get("cal_verdict", "ABSTAIN"),
                "cal_ledger_valid": underlying.get("cal_ledger_valid", False),
            }
        admission_id = underlying.get("cal_admission_id")
        if not isinstance(admission_id, str) or not admission_id:
            return {"status": "ABSTAIN", "reason": "CAL_ADMISSION_ID_MISSING"}
        self._admissions[admission_id] = {
            "underlying": dict(underlying),
            "graph_binding_hash": binding_hash,
        }
        return {
            "status": "ADMITTED",
            "run_id": binding["run_id"],
            "graph_fingerprint": binding["graph_fingerprint"],
            "cal_binding_hash": binding_hash,
            "cal_admission_id": admission_id,
            "cal_ledger_valid": underlying.get("cal_ledger_valid") is True,
            "cal_ledger_head": underlying.get("cal_ledger_head"),
        }

    def verify_graph(
        self,
        *,
        admission: Mapping[str, Any],
        binding: Mapping[str, Any],
        execution: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        admission_id = admission.get("cal_admission_id")
        stored = self._admissions.get(admission_id)
        if (
            stored is None
             or admission.get("cal_binding_hash") != stored["graph_binding_hash"]
            or _canonical_hash(binding) != stored["graph_binding_hash"]
            or execution.get("cal_binding_hash") != stored["graph_binding_hash"]
            or binding.get("run_id") != execution.get("run_id")
            or binding.get("graph_fingerprint") != execution.get("graph_fingerprint")
        ):
            return {
                "status": "ABSTAIN", "cal_verdict": "ABSTAIN",
                "cal_closure_valid": False, "cal_ledger_valid": False,
                "reason": "CAL_GRAPH_ADMISSION_BINDING_MISMATCH",
            }

        underlying = stored["underlying"]
        outputs = execution.get("outputs", {})
        node_output = outputs.get(self.node_id, {}) if isinstance(outputs, Mapping) else {}
        result = node_output.get("result", {}) if isinstance(node_output, Mapping) else {}
        result_valid = isinstance(result, Mapping)
        solver_result = result.get("opensees", {}) if result_valid else {}
        reference_result = result.get("reference", {}) if result_valid else {}
        solver_succeeded = execution.get("all_tasks_succeeded") is True and result_valid

        verification = self.structural_gate.verify(
            admission=underlying,
            solver_result=solver_result,
            reference_result=reference_result,
            tolerances=self.tolerances,
            solver_succeeded=solver_succeeded,
            execution_context={
                "graph_fingerprint": binding.get("graph_fingerprint"),
                "graph_binding_hash": admission.get("cal_binding_hash"),
                "outputs_hash": execution.get("outputs_hash"),
                "task_states": execution.get("task_states"),
                "all_tasks_succeeded": execution.get("all_tasks_succeeded"),
            },
        )
        verdict = verification.get("cal_verdict", "ABSTAIN")
        status = "VERIFIED" if verification.get("status") == "VERIFICATION_PASSED" else (
            "FAILED" if verdict == "FAIL" else "ABSTAIN"
        )
        return {
            "status": status,
            "cal_verdict": verdict,
            "cal_closure_valid": verification.get("cal_closure_valid") is True,
            "cal_ledger_valid": verification.get("cal_ledger_valid") is True,
            "run_id": execution.get("run_id"),
            "graph_fingerprint": binding.get("graph_fingerprint"),
            "cal_binding_hash": admission.get("cal_binding_hash"),
            "cal_admission_id": admission_id,
            "outputs_hash": execution.get("outputs_hash"),
            "cal_ledger_head": verification.get("cal_ledger_head"),
            "reason": verification.get("cal_reason"),
        }

    def close(self) -> None:
        self._admissions.clear()
        close = getattr(self.structural_gate, "close", None)
        if callable(close):
            close()
