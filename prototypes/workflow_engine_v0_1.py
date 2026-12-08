# Tessera Workflow Engine v0.1 — deterministic task ordering, cache and failure propagation
# Synthetic orchestration test. It does NOT execute a structural solver.

from dataclasses import dataclass, field
from hashlib import sha256
import json
import networkx as nx

TASK_STATES = {"READY","RUNNING","SUCCEEDED","FAILED","BLOCKED","STALE"}

def wf_hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=str).encode()).hexdigest()

@dataclass
class Task:
    task_id: str
    operation: str
    operation_version: str
    environment_fingerprint: str
    input_fingerprints: dict
    handler: object
    state: str = "READY"
    output: object = None
    output_fingerprint: str = ""
    cache_key: str = ""
    error: str = ""

class WorkflowEngine:
    def __init__(self):
        self.graph = nx.DiGraph()
        self.tasks = {}
        self.cache = {}  # cache_key -> (output, output_fingerprint)
        self.execution_log = []

    def add_task(self, task):
        if task.task_id in self.tasks: raise ValueError("duplicate task id")
        if task.state not in TASK_STATES: raise ValueError("invalid task state")
        self.tasks[task.task_id] = task
        self.graph.add_node(task.task_id)

    def depends_on(self, upstream_task, downstream_task):
        if upstream_task not in self.tasks or downstream_task not in self.tasks:
            raise KeyError("unknown task")
        self.graph.add_edge(upstream_task, downstream_task)

    def _cache_key(self, task):
        return wf_hash({
            "operation":task.operation,
            "operation_version":task.operation_version,
            "environment":task.environment_fingerprint,
            "inputs":task.input_fingerprints
        })

    def run(self, targets=None):
        if not nx.is_directed_acyclic_graph(self.graph):
            raise ValueError("workflow dependency cycle detected")
        selected = set(self.tasks) if targets is None else set()
        if targets is not None:
            for target in targets:
                if target not in self.tasks: raise KeyError(target)
                selected.add(target)
                selected.update(nx.ancestors(self.graph,target))
        order = [x for x in nx.topological_sort(self.graph) if x in selected]
        for task_id in order:
            task = self.tasks[task_id]
            failed_deps = [d for d in self.graph.predecessors(task_id)
                           if self.tasks[d].state in {"FAILED","BLOCKED"}]
            stale_deps = [d for d in self.graph.predecessors(task_id)
                          if self.tasks[d].state == "STALE"]
            if failed_deps or stale_deps:
                task.state = "BLOCKED"
                task.error = f"Upstream unavailable: {failed_deps + stale_deps}"
                self.execution_log.append((task_id,"BLOCKED",task.error))
                continue
            key = self._cache_key(task)
            task.cache_key = key
            if key in self.cache:
                task.output, task.output_fingerprint = self.cache[key]
                task.state = "SUCCEEDED"
                self.execution_log.append((task_id,"CACHE_HIT",key))
                continue
            task.state = "RUNNING"
            self.execution_log.append((task_id,"RUNNING",key))
            try:
                task.output = task.handler()
                task.output_fingerprint = wf_hash(task.output)
                self.cache[key] = (task.output,task.output_fingerprint)
                task.state = "SUCCEEDED"
                self.execution_log.append((task_id,"SUCCEEDED",task.output_fingerprint))
            except Exception as exc:
                task.state = "FAILED"
                task.error = f"{type(exc).__name__}: {exc}"
                self.execution_log.append((task_id,"FAILED",task.error))
                # Descendants are not run; they become blocked in topological order.
        return {k:self.tasks[k].state for k in order}

# First execution: geometry -> analysis adapter placeholder -> design check -> report.
calls = {"geometry":0,"analysis":0,"check":0,"report":0,"beam_schedule":0}
def handler(name, value):
    def run():
        calls[name] += 1
        return value
    return run

engine = WorkflowEngine()
tasks = [
    Task("T-GEOM","generate_geometry","1.0","python-env-v1",{"parameters":"param-fp-A"},handler("geometry",{"volume_m3":0.27})),
    Task("T-ANALYSIS","solver_adapter_placeholder","0.1","solver-env-v1",{"geometry":"geom-fp-A"},handler("analysis",{"status":"NOT_A_REAL_SOLVE"})),
    Task("T-CHECK","design_check_placeholder","0.1","rules-v1",{"analysis":"analysis-fp-A"},handler("check",{"status":"NOT_A_REAL_CHECK"})),
    Task("T-REPORT","render_report","1.0","report-env-v1",{"check":"check-fp-A"},handler("report",{"status":"SYNTHETIC_REPORT"})),
    Task("T-BEAM-SCHEDULE","render_beam_schedule","1.0","report-env-v1",{"beam":"beam-fp-unchanged"},handler("beam_schedule",{"status":"UNCHANGED_BRANCH"})),
]
for t in tasks: engine.add_task(t)
for a,b in [("T-GEOM","T-ANALYSIS"),("T-ANALYSIS","T-CHECK"),("T-CHECK","T-REPORT")]:
    engine.depends_on(a,b)

first = engine.run()
assert all(first[x] == "SUCCEEDED" for x in ["T-GEOM","T-ANALYSIS","T-CHECK","T-REPORT","T-BEAM-SCHEDULE"])
assert calls == {"geometry":1,"analysis":1,"check":1,"report":1,"beam_schedule":1}

# Repeat with identical operation/input/environment fingerprints: all tasks must hit cache.
second = engine.run()
assert all(second[x] == "SUCCEEDED" for x in second)
assert calls == {"geometry":1,"analysis":1,"check":1,"report":1,"beam_schedule":1}
assert sum(1 for row in engine.execution_log if row[1] == "CACHE_HIT") == 5

# Failure propagation: a failed upstream task blocks downstream tasks; it must not fabricate outputs.
bad = WorkflowEngine()
bad.add_task(Task("A","failing_op","1","env",{"x":"1"},lambda: (_ for _ in ()).throw(RuntimeError("deliberate test failure"))))
bad.add_task(Task("B","dependent_op","1","env",{"a":"unavailable"},lambda: {"should":"not run"}))
bad.add_task(Task("C","transitive_op","1","env",{"b":"unavailable"},lambda: {"should":"not run"}))
bad.depends_on("A","B"); bad.depends_on("B","C")
failure_states = bad.run()
assert failure_states == {"A":"FAILED","B":"BLOCKED","C":"BLOCKED"}
assert bad.tasks["B"].output is None and bad.tasks["C"].output is None

# Cycle detection.
cyclic = WorkflowEngine()
cyclic.add_task(Task("X","x","1","e",{},lambda: 1))
cyclic.add_task(Task("Y","y","1","e",{},lambda: 2))
cyclic.depends_on("X","Y"); cyclic.depends_on("Y","X")
try: cyclic.run()
except ValueError as exc: assert "cycle" in str(exc)
else: raise AssertionError("workflow cycle was accepted")

print("WORKFLOW ENGINE CHECKS: PASS")
print("First run states:", first)
print("Second run: 5 cache hits; handler invocation counts unchanged:", calls)
print("Failure propagation:", failure_states)
print("Cycle detection: PASS")
print("LIMITATION: handlers are synthetic; no structural solver, engineering check or production report was executed.")
