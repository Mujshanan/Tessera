"""Stateful project service wrapping VersionStore, TrussProductionWorkflow, and custom nodes."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sqlite3
import threading
import uuid

from tessera_core.production import (
    TrussProductionWorkflow,
    make_truss_snapshot,
)
from tessera_core.versioning import ProjectVersionStore, snapshot_fingerprint
from tessera_server.graph_registry import (
    DEFAULT_CUSTOM_MODEL_CODE,
    EDGES,
    NODE_SPECS,
    inspect_core_node_source,
)
from tessera_server.sandbox import code_sha256, execute_custom_model_script

DEFAULT_PROJECT_ID = "TRUSS-WORKPLACE-01"


class WorkplaceService:
    """Thread-safe service managing local SQLite revisions, workflow runs, and 3D payloads."""

    def __init__(self, database_path: str = ".tessera/workplace.sqlite"):
        if database_path != ":memory:":
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        conn = sqlite3.connect(
            database_path,
            timeout=30,
            isolation_level=None,
            check_same_thread=False,
        )
        if database_path != ":memory:":
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
        self.store = ProjectVersionStore(database_path, connection=conn)
        self.project_id = DEFAULT_PROJECT_ID
        self.branch = "main"
        self.last_run_result: dict | None = None
        self.last_custom_meta: dict = {
            "enabled": False,
            "code": DEFAULT_CUSTOM_MODEL_CODE,
            "code_sha256": code_sha256(DEFAULT_CUSTOM_MODEL_CODE),
            "stdout": "",
            "duration_ms": None,
            "error": None,
        }
        self._ensure_initialized()

    def _ensure_initialized(self) -> None:
        exists = self.store.db.execute(
            "SELECT 1 FROM projects WHERE project_id=?", (self.project_id,)
        ).fetchone()
        if exists is None:
            snapshot = make_truss_snapshot()
            rev_id = self.store.create_project(
                self.project_id,
                snapshot,
                author="tessera-init",
                message="Initial 2D reference truss",
            )
            self._execute_revision(rev_id, custom_enabled=False, custom_code=DEFAULT_CUSTOM_MODEL_CODE)
        else:
            head = self.store.branch_head(self.project_id, self.branch)
            rev = self.store.get_revision(head["revision_id"])
            custom_obj = rev["snapshot"].get("objects", {}).get("CUSTOM-MODEL-SCRIPT")
            custom_enabled = bool(custom_obj and custom_obj.get("payload", {}).get("enabled"))
            custom_code = (
                custom_obj["payload"].get("source", DEFAULT_CUSTOM_MODEL_CODE)
                if custom_obj else DEFAULT_CUSTOM_MODEL_CODE
            )
            self._execute_revision(
                head["revision_id"],
                custom_enabled=custom_enabled,
                custom_code=custom_code,
            )

    def _execute_revision(self, revision_id: str, *, custom_enabled: bool, custom_code: str) -> dict:
        workflow = TrussProductionWorkflow(self.store, self.project_id, branch=self.branch)
        stdout = ""
        duration_ms = None
        custom_error = None
        code_hash = code_sha256(custom_code)

        if custom_enabled:
            model_task = workflow.engine.tasks["MODEL"]
            model_task.operation = "custom_python_truss_generation"
            model_task.version = code_hash[:12]
            model_task.environment = "tessera-sandbox-subprocess"

            def custom_handler(ctx):
                nonlocal stdout, duration_ms, custom_error
                try:
                    outcome = execute_custom_model_script(custom_code, ctx["upstream"]["STRUCTURE_INPUT"])
                    stdout = outcome["stdout"]
                    duration_ms = outcome["duration_ms"]
                    return outcome["model"]
                except Exception as exc:
                    custom_error = str(exc)
                    raise

            model_task.handler = workflow._counted("model", custom_handler)

        run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        result = workflow.run(revision_id, run_id)
        if custom_enabled and result["failure_details"].get("MODEL") and custom_error is None:
            custom_error = result["failure_details"]["MODEL"]

        self.last_custom_meta = {
            "enabled": custom_enabled,
            "code": custom_code,
            "code_sha256": code_hash,
            "stdout": stdout,
            "duration_ms": duration_ms,
            "error": custom_error,
        }
        self.last_run_result = {
            "result": result,
            "outputs": {
                tid: task.output
                for tid, task in workflow.engine.tasks.items()
            },
            "ledger_states": self._latest_ledger_states(run_id),
        }
        return self._build_workspace_state()

    def _latest_ledger_states(self, run_id: str) -> dict[str, str]:
        rows = self.store.db.execute(
            "SELECT task_id, state FROM task_events WHERE run_id=? ORDER BY event_id",
            (run_id,),
        ).fetchall()
        latest = {}
        for row in rows:
            latest[row["task_id"]] = row["state"]
        return latest

    def run_update(
        self,
        *,
        structure: dict | None = None,
        load_N: float | None = None,
        custom_enabled: bool | None = None,
        custom_code: str | None = None,
        message: str = "Interactive parameter update",
    ) -> dict:
        with self._lock:
            head = self.store.branch_head(self.project_id, self.branch)
            current_rev = self.store.get_revision(head["revision_id"])
            snapshot = deepcopy(current_rev["snapshot"])

            if structure is not None:
                for key in ("span_m", "rise_m", "area_m2", "elastic_modulus_pa", "steel_density_kg_m3"):
                    if key in structure:
                        snapshot["objects"]["TRUSS-STRUCTURE"]["payload"][key] = float(structure[key])
            if load_N is not None:
                snapshot["objects"]["LOAD-CASE-01"]["payload"]["load_N"] = float(load_N)

            prev_custom = snapshot["objects"].get("CUSTOM-MODEL-SCRIPT", {}).get("payload", {})
            next_enabled = self.last_custom_meta["enabled"] if custom_enabled is None else bool(custom_enabled)
            next_code = self.last_custom_meta["code"] if custom_code is None else str(custom_code)

            if next_enabled or "CUSTOM-MODEL-SCRIPT" in snapshot["objects"] or prev_custom:
                snapshot["objects"]["CUSTOM-MODEL-SCRIPT"] = {
                    "object_type": "PYTHON_SCRIPT_NODE",
                    "payload": {
                        "enabled": next_enabled,
                        "source": next_code,
                        "code_sha256": code_sha256(next_code),
                    },
                }

            target_rev_id = self.store.commit_snapshot(
                self.project_id,
                snapshot,
                expected_head_revision_id=head["revision_id"],
                branch=self.branch,
                author="engineer-ui",
                message=message,
            )
            return self._execute_revision(
                target_rev_id,
                custom_enabled=next_enabled,
                custom_code=next_code,
            )

    def fork_model_node(self) -> dict:
        return self.run_update(
            custom_enabled=True,
            custom_code=self.last_custom_meta["code"] or DEFAULT_CUSTOM_MODEL_CODE,
            message="Fork MODEL node to editable Python script",
        )

    def reset_model_node(self) -> dict:
        return self.run_update(
            custom_enabled=False,
            message="Reset MODEL node to CORE_VERIFIED builder",
        )

    def get_node_source(self, node_id: str) -> dict:
        with self._lock:
            if node_id == "MODEL" and self.last_custom_meta["enabled"]:
                return {
                    "node_id": "MODEL",
                    "label": "Parametric Truss Model (Custom Python)",
                    "provenance": "CUSTOM_SCRIPT",
                    "editable": True,
                    "forkable": False,
                    "module": "sandbox.user_script",
                    "symbol": "build_model",
                    "file_path": "revision://CUSTOM-MODEL-SCRIPT",
                    "start_line": 1,
                    "source": self.last_custom_meta["code"],
                    "code_sha256": self.last_custom_meta["code_sha256"],
                    "stdout": self.last_custom_meta["stdout"],
                    "duration_ms": self.last_custom_meta["duration_ms"],
                    "error": self.last_custom_meta["error"],
                }
            return inspect_core_node_source(node_id)

    def list_revisions(self) -> list[dict]:
        with self._lock:
            rows = self.store.db.execute(
                """SELECT revision_id, parent_revision_id, snapshot_fingerprint,
                          created_at, author, message
                   FROM revisions WHERE project_id=? ORDER BY rowid DESC LIMIT 25""",
                (self.project_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def diff_revision(self, revision_id: str) -> dict:
        with self._lock:
            rev = self.store.get_revision(revision_id)
            parent_id = rev["parent_revision_id"]
            if parent_id is None:
                return {"revision_id": revision_id, "parent_revision_id": None, "added": [], "removed": [], "modified": [], "changes": []}
            cmp = self.store.compare_revisions(parent_id, revision_id)
            return {**cmp, "changes": _flatten_comparison(cmp)}

    def get_workspace_state(self) -> dict:
        with self._lock:
            return self._build_workspace_state()

    def _build_workspace_state(self) -> dict:
        head = self.store.branch_head(self.project_id, self.branch)
        rev = self.store.get_revision(head["revision_id"])
        snapshot = rev["snapshot"]
        structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
        load_case = snapshot["objects"]["LOAD-CASE-01"]["payload"]

        run_bundle = self.last_run_result or {}
        run_res = run_bundle.get("result", {})
        outputs = run_bundle.get("outputs", {})
        ledger_states = run_bundle.get("ledger_states", {})
        task_states = run_res.get("task_states", {})
        failures = run_res.get("failure_details", {})

        nodes_payload = []
        for spec in NODE_SPECS:
            nid = spec["id"]
            is_custom = nid == "MODEL" and self.last_custom_meta["enabled"]
            nodes_payload.append({
                "id": nid,
                "label": spec["label"] + (" (Custom)" if is_custom else ""),
                "subtitle": "Sandboxed user Python script" if is_custom else spec["subtitle"],
                "category": spec["category"],
                "position": spec["position"],
                "state": task_states.get(nid, "READY"),
                "ledger_state": ledger_states.get(nid, task_states.get(nid, "READY")),
                "provenance": "CUSTOM_SCRIPT" if is_custom else "CORE_VERIFIED",
                "forkable": bool(spec.get("forkable")) and not is_custom,
                "error": failures.get(nid),
                "summary": _summarize_node_output(nid, outputs.get(nid)),
            })

        edges_payload = [
            {"id": f"{src}->{dst}", "source": src, "target": dst}
            for src, dst in EDGES
        ]

        scene = _build_scene_payload(
            model=outputs.get("MODEL"),
            solver=outputs.get("SOLVER"),
            quantities=outputs.get("QUANTITIES"),
            load_case=load_case,
        )

        report = run_res.get("report")
        cal_output = outputs.get("CAL")
        revisions = [
            dict(r) for r in self.store.db.execute(
                """SELECT revision_id, parent_revision_id, snapshot_fingerprint,
                          created_at, author, message
                   FROM revisions WHERE project_id=? ORDER BY rowid DESC LIMIT 20""",
                (self.project_id,),
            ).fetchall()
        ]
        diff = (
            _flatten_comparison(
                self.store.compare_revisions(rev["parent_revision_id"], rev["revision_id"])
            )
            if rev["parent_revision_id"] else []
        )

        return {
            "project_id": self.project_id,
            "branch": self.branch,
            "revision_id": rev["revision_id"],
            "parent_revision_id": rev["parent_revision_id"],
            "snapshot_fingerprint": snapshot_fingerprint(snapshot),
            "parameters": {
                "structure": structure,
                "load_case": load_case,
            },
            "custom_model": self.last_custom_meta,
            "nodes": nodes_payload,
            "edges": edges_payload,
            "scene": scene,
            "cal_verification": cal_output,
            "report": report,
            "failure_details": failures,
            "call_counts": run_res.get("call_counts", {}),
            "revisions": revisions,
            "diff_from_parent": diff,
        }


def _flatten_comparison(cmp: dict) -> list[dict]:
    flat = []
    for obj_id in cmp.get("added", []):
        flat.append({"object_id": obj_id, "path": obj_id, "kind": "added"})
    for obj_id in cmp.get("removed", []):
        flat.append({"object_id": obj_id, "path": obj_id, "kind": "removed"})
    for mod in cmp.get("modified", []):
        obj_id = mod["object_id"]
        for ch in mod.get("changes", []):
            flat.append({
                "object_id": obj_id,
                "path": f"{obj_id}.{ch['path']}",
                "kind": ch["kind"],
                "before": ch.get("before"),
                "after": ch.get("after"),
            })
    return flat


def _summarize_node_output(node_id: str, output) -> str:
    if output is None:
        return "—"
    if node_id == "STRUCTURE_INPUT":
        return f"L={output['span_m']:.2f}m, H={output['rise_m']:.2f}m"
    if node_id == "LOAD_INPUT":
        return f"Fy = -{output['load_N']/1000:.1f} kN"
    if node_id == "MODEL":
        return f"{len(output['nodes'])} nodes · {len(output['members'])} members"
    if node_id in ("SOLVER", "REFERENCE"):
        max_u = max(
            (abs(dx) ** 2 + abs(dy) ** 2) ** 0.5
            for dx, dy in output["displacements"].values()
        )
        return f"max |u| = {max_u * 1000:.3f} mm"
    if node_id == "QUANTITIES":
        return f"{output['total_steel_mass_kg']:.2f} kg"
    if node_id == "CAL":
        return output.get("status", "—")
    if node_id == "EVIDENCE":
        return f"sha:{output['record']['integrity_sha256'][:10]}"
    if node_id == "REPORT":
        return output.get("approval_status", "—")
    if node_id == "CAL_ADMISSION":
        return output.get("status", "ADMITTED")
    return "OK"


def _build_scene_payload(*, model: dict | None, solver: dict | None, quantities: dict | None, load_case: dict) -> dict | None:
    if not model:
        return None
    disps = solver["displacements"] if solver else {}
    reactions = solver["reactions"] if solver else {}
    axial = solver["axial_forces"] if solver else {}
    qty_by_id = {
        row["member_id"]: row
        for row in (quantities["member_quantities"] if quantities else [])
    }

    nodes_out = []
    for nid, (x, y) in sorted(model["nodes"].items()):
        dx, dy = disps.get(nid, (0.0, 0.0))
        rx, ry = reactions.get(nid, (0.0, 0.0))
        nodes_out.append({
            "id": nid,
            "x": x,
            "y": y,
            "z": 0.0,
            "dx": dx,
            "dy": dy,
            "dz": 0.0,
            "support": model["supports"].get(nid, (0, 0)),
            "reaction": [rx, ry],
            "is_loaded": nid == model["load_node"],
            "load_N": -float(load_case["load_N"]) if nid == model["load_node"] else 0.0,
        })

    members_out = []
    for member in model["members"]:
        mid = member["id"]
        force_n = float(axial.get(mid, 0.0))
        area_m2 = float(member["area"])
        stress_mpa = (force_n / area_m2) / 1e6 if area_m2 > 0 else 0.0
        qrow = qty_by_id.get(mid, {})
        members_out.append({
            "id": mid,
            "i": member["i"],
            "j": member["j"],
            "role": member.get("role", f"MEMBER_{mid}"),
            "area_m2": area_m2,
            "axial_force_N": force_n,
            "stress_MPa": stress_mpa,
            "length_m": qrow.get("length_m"),
            "mass_kg": qrow.get("mass_kg"),
        })

    max_disp_m = max(
        ((n["dx"] ** 2 + n["dy"] ** 2) ** 0.5 for n in nodes_out),
        default=0.0,
    )
    max_abs_force_N = max((abs(m["axial_force_N"]) for m in members_out), default=0.0)
    return {
        "nodes": nodes_out,
        "members": members_out,
        "max_displacement_m": max_disp_m,
        "max_abs_force_N": max_abs_force_N,
    }
