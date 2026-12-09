"""AST-checked isolated subprocess runner for editable Python script nodes."""
from __future__ import annotations

import ast
from hashlib import sha256
import json
import subprocess
import sys
import time

ALLOWED_IMPORTS = frozenset({"math", "numpy"})
FORBIDDEN_NAMES = frozenset({
    "__import__", "eval", "exec", "compile", "open", "input",
    "globals", "locals", "vars", "getattr", "setattr", "delattr",
})

_RUNNER_HARNESS = """
import contextlib
import io
import json
import math
import sys
import traceback

try:
    import numpy as np
except Exception:
    np = None

payload = json.loads(sys.stdin.read())
source = payload["source"]
inputs = payload["inputs"]
stdout_buf = io.StringIO()
namespace = {"__builtins__": __builtins__, "math": math}
if np is not None:
    namespace["np"] = np
    namespace["numpy"] = np

try:
    with contextlib.redirect_stdout(stdout_buf):
        exec(compile(source, "<tessera-custom-node>", "exec"), namespace)
        fn = namespace.get("build_model")
        if not callable(fn):
            raise ValueError("Custom script must define a callable `build_model(inputs)` function.")
        result = fn(inputs)
    sys.stdout.write(json.dumps({
        "ok": True,
        "result": result,
        "stdout": stdout_buf.getvalue(),
    }))
except Exception as exc:
    sys.stdout.write(json.dumps({
        "ok": False,
        "error": f"{type(exc).__name__}: {exc}",
        "traceback": traceback.format_exc(),
        "stdout": stdout_buf.getvalue(),
    }))
"""


def code_sha256(source: str) -> str:
    """Return a deterministic SHA-256 digest of Python source code."""
    return sha256(source.encode("utf-8")).hexdigest()


def validate_custom_python_ast(source: str) -> None:
    """Reject syntax errors, disallowed imports, and unsafe builtins."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Custom Python source must be non-empty.")
    try:
        tree = ast.parse(source, filename="<tessera-custom-node>", mode="exec")
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError at line {exc.lineno}: {exc.msg}") from exc

    has_build_model = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "build_model":
            has_build_model = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    raise ValueError(f"Disallowed import '{alias.name}'. Allowed: {sorted(ALLOWED_IMPORTS)}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in ALLOWED_IMPORTS:
                raise ValueError(f"Disallowed import from '{node.module}'. Allowed: {sorted(ALLOWED_IMPORTS)}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            raise ValueError(f"Disallowed builtin or symbol '{node.id}'.")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError(f"Disallowed dunder attribute access '{node.attr}'.")

    if not has_build_model:
        raise ValueError("Custom script must define `def build_model(inputs):` returning a truss model dict.")


def _normalize_truss_model(raw: dict) -> dict:
    """Normalize JSON-decoded truss model keys (integer node IDs, tuple coords)."""
    if not isinstance(raw, dict):
        raise ValueError("build_model(inputs) must return a dict.")
    for required in ("nodes", "members", "E", "supports", "load_node"):
        if required not in raw:
            raise ValueError(f"Custom truss model missing required key '{required}'.")

    nodes = {int(k): (float(v[0]), float(v[1])) for k, v in raw["nodes"].items()}
    supports = {int(k): (int(v[0]), int(v[1])) for k, v in raw["supports"].items()}
    members = []
    for m in raw["members"]:
        members.append({
            "id": int(m["id"]),
            "i": int(m["i"]),
            "j": int(m["j"]),
            "area": float(m["area"]),
            "role": str(m.get("role", f"MEMBER_{m['id']}")),
        })
    return {
        "nodes": nodes,
        "members": members,
        "E": float(raw["E"]),
        "supports": supports,
        "load_node": int(raw["load_node"]),
    }


def execute_custom_model_script(source: str, inputs: dict, *, timeout_s: float = 4.0) -> dict:
    """Validate and run a custom truss generator script in an isolated subprocess."""
    validate_custom_python_ast(source)
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-I", "-c", _RUNNER_HARNESS],
        input=json.dumps({"source": source, "inputs": inputs}),
        text=True,
        capture_output=True,
        timeout=timeout_s,
        check=False,
    )
    duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(f"Sandbox exited with code {proc.returncode}: {proc.stderr.strip()}")
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Sandbox returned invalid JSON: {proc.stdout!r} {proc.stderr!r}") from exc

    if not envelope.get("ok"):
        raise RuntimeError(envelope.get("error") or "Custom script execution failed")

    model = _normalize_truss_model(envelope["result"])
    return {
        "model": model,
        "stdout": envelope.get("stdout", ""),
        "duration_ms": duration_ms,
        "code_sha256": code_sha256(source),
    }
