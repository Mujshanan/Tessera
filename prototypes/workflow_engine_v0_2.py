# Tessera Workflow Engine v0.2 — dependency-aware cache + persistent SQLite execution ledger
# Self-contained regression harness. Synthetic task handlers only; no engineering solver is executed.

import sqlite3, json, hashlib, time
import networkx as nx

def stable_hash(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",",":"), allow_nan=False, default=str).encode()).hexdigest()

class ExecutionLedger:
    def __init__(self, connection=None):
        self.db = connection or sqlite3.connect(":memory:")
        self.db.execute("""CREATE TABLE IF NOT EXISTS task_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL, task_id TEXT NOT NULL, state TEXT NOT NULL,
            cache_key TEXT, input_fingerprint TEXT, output_fingerprint TEXT,
            event_json TEXT NOT NULL
        )""")
        self.db.commit()
    def record(self, run_id, task_id, state, cache_key=None, input_fp=None, output_fp=None, details=None):
        payload = {"details":details or {}, "recorded_unix":time.time()}
        self.db.execute("""INSERT INTO task_events
            (run_id,task_id,state,cache_key,input_fingerprint,output_fingerprint,event_json)
            VALUES (?,?,?,?,?,?,?)""",
            (run_id,task_id,state,cache_key,input_fp,output_fp,json.dumps(payload,sort_keys=True)))
        self.db.commit()
    def rows(self):
        return self.db.execute("SELECT run_id,task_id,state,cache_key,input_fingerprint,output_fingerprint FROM task_events ORDER BY event_id").fetchall()

class TaskDef:
    def __init__(self, task_id, operation, version, environment, static_inputs, handler):
        self.id=task_id; self.operation=operation; self.version=version
        self.environment=environment; self.static_inputs=static_inputs; self.handler=handler
        self.state="READY"; self.output=None; self.output_fp=None

class DurableWorkflow:
    def __init__(self, ledger=None):
        self.g=nx.DiGraph(); self.tasks={}; self.cache={}; self.ledger=ledger or ExecutionLedger()
    def add(self,t):
        if t.id in self.tasks: raise ValueError("duplicate task")
        self.tasks[t.id]=t; self.g.add_node(t.id)
    def depends(self,a,b):
        if a not in self.tasks or b not in self.tasks: raise KeyError("unknown task")
        self.g.add_edge(a,b)
    def run(self,run_id,targets=None):
        if not nx.is_directed_acyclic_graph(self.g): raise ValueError("dependency cycle")
        selected=set(self.tasks) if targets is None else set()
        if targets is not None:
            for x in targets:
                if x not in self.tasks: raise KeyError(x)
                selected.add(x); selected.update(nx.ancestors(self.g,x))
        results={}
        for tid in [x for x in nx.topological_sort(self.g) if x in selected]:
            t=self.tasks[tid]
            deps=list(self.g.predecessors(tid))
            blocked=[d for d in deps if self.tasks[d].state not in {"SUCCEEDED"}]
            if blocked:
                t.state="BLOCKED"; t.output=None; t.output_fp=None
                self.ledger.record(run_id,tid,"BLOCKED",details={"blocked_by":blocked})
                results[tid]=t.state; continue
            upstream={d:self.tasks[d].output_fp for d in deps}
            input_bundle={"static_inputs":t.static_inputs,"upstream_outputs":upstream}
            input_fp=stable_hash(input_bundle)
            key=stable_hash({"operation":t.operation,"version":t.version,
                             "environment":t.environment,"input_fingerprint":input_fp})
            if key in self.cache:
                t.output,t.output_fp=self.cache[key]; t.state="SUCCEEDED"
                self.ledger.record(run_id,tid,"CACHE_HIT",key,input_fp,t.output_fp)
            else:
                t.state="RUNNING"; self.ledger.record(run_id,tid,"RUNNING",key,input_fp)
                try:
                    t.output=t.handler({ "inputs":t.static_inputs, "upstream":{d:self.tasks[d].output for d in deps} })
                    t.output_fp=stable_hash(t.output); t.state="SUCCEEDED"
                    self.cache[key]=(t.output,t.output_fp)
                    self.ledger.record(run_id,tid,"SUCCEEDED",key,input_fp,t.output_fp)
                except Exception as exc:
                    t.state="FAILED"; t.output=None; t.output_fp=None
                    self.ledger.record(run_id,tid,"FAILED",key,input_fp,details={"error":f"{type(exc).__name__}: {exc}"})
            results[tid]=t.state
        return results

# Build: parameters -> geometry -> analysis -> check -> report; independent beam schedule.
calls={"geometry":0,"analysis":0,"check":0,"report":0,"beam":0}
def make_handler(name,fn):
    def h(ctx):
        calls[name]+=1
        return fn(ctx)
    return h

wf=DurableWorkflow()
wf.add(TaskDef("PARAM","parameter_snapshot","1","py-env",{"width_m":0.30,"depth_m":0.30,"length_m":3.0},
               make_handler("geometry",lambda c: c["inputs"])))
wf.add(TaskDef("GEOM","member_geometry","1","geom-env",{},
               make_handler("geometry",lambda c: {"volume_m3":c["upstream"]["PARAM"]["width_m"]*c["upstream"]["PARAM"]["depth_m"]*c["upstream"]["PARAM"]["length_m"]})))
wf.add(TaskDef("ANALYSIS","solver_adapter","0.1","solver-env",{"solver":"PLACEHOLDER"},
               make_handler("analysis",lambda c: {"input_geometry":c["upstream"]["GEOM"],"note":"synthetic adapter output"})))
wf.add(TaskDef("CHECK","design_check","0.1","rules-v1",{},
               make_handler("check",lambda c: {"analysis":c["upstream"]["ANALYSIS"],"note":"synthetic check"})))
wf.add(TaskDef("REPORT","report","1","report-env",{},
               make_handler("report",lambda c: {"check":c["upstream"]["CHECK"],"note":"synthetic report"})))
wf.add(TaskDef("BEAM","beam_schedule","1","report-env",{"beam_id":"B-01"},
               make_handler("beam",lambda c: {"beam":"unchanged"})))
for a,b in [("PARAM","GEOM"),("GEOM","ANALYSIS"),("ANALYSIS","CHECK"),("CHECK","REPORT")]: wf.depends(a,b)

r1=wf.run("RUN-001")
assert all(r1[k]=="SUCCEEDED" for k in wf.tasks)
first_calls=dict(calls)
r2=wf.run("RUN-002")
assert all(r2[k]=="SUCCEEDED" for k in wf.tasks)
assert calls==first_calls, "identical run should be entirely cache hits"

# Change only the upstream parameter payload. It changes its fingerprint and therefore
# the dynamic input fingerprint/cache key of every dependent task; BEAM remains cacheable.
wf.tasks["PARAM"].static_inputs={"width_m":0.35,"depth_m":0.30,"length_m":3.0}
r3=wf.run("RUN-003")
assert all(r3[k]=="SUCCEEDED" for k in wf.tasks)
assert wf.tasks["GEOM"].output["volume_m3"] == 0.315
assert calls["geometry"] > first_calls["geometry"]
assert calls["analysis"] > first_calls["analysis"]
assert calls["check"] > first_calls["check"]
assert calls["report"] > first_calls["report"]
assert calls["beam"] == first_calls["beam"], "unrelated branch should remain cached"

ledger_rows=wf.ledger.rows()
assert len(ledger_rows) >= 18
assert any(row[2]=="CACHE_HIT" for row in ledger_rows)
assert any(row[2]=="SUCCEEDED" for row in ledger_rows)

# Persistent-ledger behaviour: same SQLite connection can be reopened by another ledger instance.
second_view=ExecutionLedger(wf.ledger.db)
assert len(second_view.rows())==len(ledger_rows)

print("DEPENDENCY-AWARE CACHE INVALIDATION: PASS")
print("Run 1:",r1)
print("Run 2: identical inputs reused all cached outputs")
print("Run 3 after width change:",r3)
print("Handler calls:",calls)
print("Persistent SQLite ledger rows:",len(ledger_rows))
print("Unchanged beam branch reused cache:",calls["beam"]==first_calls["beam"])
print("LIMITATION: handlers are synthetic; SQLite is in-memory in this test; no real solver or engineering validation.")
