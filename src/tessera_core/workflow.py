"""Prototype workflow execution core extracted from notebook experiment v0.2.

The default event ledger is in-memory. Durable storage, locking, concurrency,
retries, cancellation and crash recovery are not implemented.
"""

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

class WorkflowEngine:
    def __init__(self, ledger=None):
        self.g=nx.DiGraph(); self.tasks={}; self.cache={}; self.ledger=ledger or ExecutionLedger()
    def add_task(self,t):
        if t.id in self.tasks: raise ValueError("duplicate task")
        self.tasks[t.id]=t; self.g.add_node(t.id)
    def depends_on(self,a,b):
        if a not in self.tasks or b not in self.tasks: raise KeyError("unknown task")
        self.g.add_edge(a,b)
    def run(self,run_id,targets=None,revision_id=None):
        """Run selected tasks and tag every ledger event with its project revision."""
        if revision_id is not None and not isinstance(revision_id, str):
            raise TypeError("revision_id must be a string or None")
        revision_details = {"revision_id": revision_id} if revision_id else {}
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
                self.ledger.record(run_id,tid,"BLOCKED",details={**revision_details,"blocked_by":blocked})
                results[tid]=t.state; continue
            upstream={d:self.tasks[d].output_fp for d in deps}
            input_bundle={"static_inputs":t.static_inputs,"upstream_outputs":upstream}
            input_fp=stable_hash(input_bundle)
            key=stable_hash({"operation":t.operation,"version":t.version,
                             "environment":t.environment,"input_fingerprint":input_fp})
            if key in self.cache:
                t.output,t.output_fp=self.cache[key]; t.state="SUCCEEDED"
                self.ledger.record(run_id,tid,"CACHE_HIT",key,input_fp,t.output_fp,revision_details)
            else:
                t.state="RUNNING"; self.ledger.record(run_id,tid,"RUNNING",key,input_fp,details=revision_details)
                try:
                    t.output=t.handler({ "inputs":t.static_inputs, "upstream":{d:self.tasks[d].output for d in deps} })
                    t.output_fp=stable_hash(t.output); t.state="SUCCEEDED"
                    self.cache[key]=(t.output,t.output_fp)
                    self.ledger.record(run_id,tid,"SUCCEEDED",key,input_fp,t.output_fp,revision_details)
                except Exception as exc:
                    t.state="FAILED"; t.output=None; t.output_fp=None
                    self.ledger.record(run_id,tid,"FAILED",key,input_fp,details={**revision_details,"error":f"{type(exc).__name__}: {exc}"})
            results[tid]=t.state
        return results

