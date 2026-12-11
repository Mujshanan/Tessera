"""Prototype workflow execution core extracted from notebook experiment v0.2.

The default event ledger is in-memory. Durable storage, locking, concurrency,
retries, cancellation and crash recovery are not implemented.
"""

import sqlite3, json, hashlib, time, math
import networkx as nx

def _canonical_json(value):
    """Serialize workflow values deterministically or reject non-canonical data.

    The workflow cache supports JSON scalars/containers plus tuples and scalar
    mapping keys. Tuples and mappings are tagged so their types survive cache
    round-trips. Arbitrary objects, non-finite floats, and unsupported mapping
    keys are rejected; they are never fingerprinted through str().
    """
    packed = _pack_cache_value(value)
    return json.dumps(
        packed,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def stable_hash(x):
    return hashlib.sha256(_canonical_json(x).encode("utf-8")).hexdigest()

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

def _pack_cache_value(value):
    """Validate and encode supported workflow values deterministically."""
    if isinstance(value, dict):
        packed_items = []
        for key, item in value.items():
            if not (key is None or isinstance(key, (str, bool, int, float))):
                raise TypeError(
                    "Unsupported workflow mapping key type: "
                    f"{type(key).__name__}"
                )
            if isinstance(key, float) and not math.isfinite(key):
                raise ValueError("Workflow mapping keys must not contain NaN or infinity")
            packed_key = _pack_cache_value(key)
            packed_items.append((json.dumps(
                packed_key, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            ), [packed_key, _pack_cache_value(item)]))
        packed_items.sort(key=lambda pair: pair[0])
        return {
            "__tessera_cache_type__": "dict",
            "items": [item for _, item in packed_items],
        }
    if isinstance(value, tuple):
        return {
            "__tessera_cache_type__": "tuple",
            "items": [_pack_cache_value(item) for item in value],
        }
    if isinstance(value, list):
        return [_pack_cache_value(item) for item in value]
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Workflow values must not contain NaN or infinity")
        return value
    raise TypeError(f"Unsupported workflow value type: {type(value).__name__}")



def _clone_cache_value(value):
    """Copy a validated workflow value across an ownership boundary."""
    return _unpack_cache_value(_pack_cache_value(value))


def _unpack_cache_value(value):
    if isinstance(value, list):
        return [_unpack_cache_value(item) for item in value]
    if isinstance(value, dict):
        kind = value.get("__tessera_cache_type__")
        if kind == "dict" and set(value) == {"__tessera_cache_type__", "items"}:
            return {
                _unpack_cache_value(key): _unpack_cache_value(item)
                for key, item in value["items"]
            }
        if kind == "tuple" and set(value) == {"__tessera_cache_type__", "items"}:
            return tuple(_unpack_cache_value(item) for item in value["items"])
        return {key: _unpack_cache_value(item) for key, item in value.items()}
    return value


class SQLiteWorkflowCache:
    """Content-addressed task-output cache stored in the project SQLite database."""

    def __init__(self, connection):
        self.db = connection
        self.db.execute("""CREATE TABLE IF NOT EXISTS workflow_cache (
            cache_key TEXT PRIMARY KEY,
            output_json TEXT NOT NULL,
            output_fingerprint TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        self.db.commit()

    def get(self, cache_key):
        row = self.db.execute(
            "SELECT output_json,output_fingerprint FROM workflow_cache WHERE cache_key=?",
            (cache_key,),
        ).fetchone()
        if row is None:
            return None
        output_json, output_fingerprint = row
        return _unpack_cache_value(json.loads(output_json)), output_fingerprint

    def set(self, cache_key, output, output_fingerprint):
        encoded = json.dumps(
            _pack_cache_value(output), sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        )
        self.db.execute(
            """INSERT INTO workflow_cache(cache_key,output_json,output_fingerprint)
            VALUES (?,?,?) ON CONFLICT(cache_key) DO UPDATE SET
            output_json=excluded.output_json,
            output_fingerprint=excluded.output_fingerprint""",
            (cache_key, encoded, output_fingerprint),
        )
        self.db.commit()


class TaskDef:
    def __init__(self, task_id, operation, version, environment, static_inputs, handler):
        self.id=task_id; self.operation=operation; self.version=version
        self.environment=environment; self.static_inputs=static_inputs; self.handler=handler
        self.state="READY"; self.output=None; self.output_fp=None

class WorkflowEngine:
    def __init__(self, ledger=None, cache_backend=None):
        self.g=nx.DiGraph(); self.tasks={}; self.cache={}; self.ledger=ledger or ExecutionLedger()
        self.cache_backend=cache_backend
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
            cached = self.cache_backend.get(key) if self.cache_backend is not None else self.cache.get(key)
            cache_hit = False
            if cached is not None:
                try:
                    cached_output, cached_fp = cached
                    cached_snapshot = _clone_cache_value(cached_output)
                    cache_hit = stable_hash(cached_snapshot) == cached_fp
                except (TypeError, ValueError):
                    cache_hit = False
                if cache_hit:
                    t.output = _clone_cache_value(cached_snapshot)
                    t.output_fp = cached_fp
                    t.state = "SUCCEEDED"
                    self.ledger.record(run_id,tid,"CACHE_HIT",key,input_fp,t.output_fp,revision_details)
            if not cache_hit:
                t.state="RUNNING"; self.ledger.record(run_id,tid,"RUNNING",key,input_fp,details=revision_details)
                try:
                    handler_context = {
                        "inputs": _clone_cache_value(t.static_inputs),
                        "upstream": {d: _clone_cache_value(self.tasks[d].output) for d in deps},
                    }
                    produced = t.handler(handler_context)
                    snapshot = _clone_cache_value(produced)
                    output_fp = stable_hash(snapshot)
                    t.output = _clone_cache_value(snapshot)
                    t.output_fp = output_fp
                    t.state = "SUCCEEDED"
                    if self.cache_backend is not None:
                        self.cache_backend.set(key, _clone_cache_value(snapshot), output_fp)
                    else:
                        self.cache[key] = (_clone_cache_value(snapshot), output_fp)
                    self.ledger.record(run_id,tid,"SUCCEEDED",key,input_fp,t.output_fp,revision_details)
                except Exception as exc:
                    t.state="FAILED"; t.output=None; t.output_fp=None
                    self.ledger.record(run_id,tid,"FAILED",key,input_fp,details={**revision_details,"error":f"{type(exc).__name__}: {exc}"})
            results[tid]=t.state
        return results

