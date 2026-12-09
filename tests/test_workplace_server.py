from fastapi.testclient import TestClient

from tessera_server.app import create_app


def test_workspace_initial_state_and_core_source_inspection():
    app = create_app(":memory:")
    client = TestClient(app)

    state = client.get("/api/workspace").json()
    assert state["project_id"] == "TRUSS-WORKPLACE-01"
    assert state["cal_verification"]["status"] == "VERIFICATION_PASSED"
    assert state["report"]["approval_status"] == "AWAITING_ENGINEER"
    assert len(state["nodes"]) == 10
    assert len(state["scene"]["members"]) == 3

    src = client.get("/api/nodes/MODEL/source").json()
    assert src["provenance"] == "CORE_VERIFIED"
    assert src["editable"] is False
    assert "def build_truss_model" in src["source"]


def test_fork_custom_script_executes_sandbox_and_rejects_unsafe_code():
    app = create_app(":memory:")
    client = TestClient(app)

    forked = client.post("/api/nodes/MODEL/fork").json()
    assert forked["custom_model"]["enabled"] is True
    model_node = next(n for n in forked["nodes"] if n["id"] == "MODEL")
    assert model_node["provenance"] == "CUSTOM_SCRIPT"

    # Modify into a 4-node, 5-member truss in sandboxed Python (node 3 remains loaded apex)
    custom_code = """
def build_model(inputs):
    span = float(inputs["span_m"])
    rise = float(inputs["rise_m"])
    area = float(inputs["area_m2"])
    E = float(inputs["elastic_modulus_pa"])
    print("building 5-member king-post")
    return {
        "nodes": {
            1: (0.0, 0.0),
            2: (span, 0.0),
            3: (span / 2.0, rise),
            4: (span / 2.0, 0.0),
        },
        "members": [
            {"id": 1, "i": 1, "j": 4, "area": area, "role": "LEFT_CHORD"},
            {"id": 2, "i": 4, "j": 2, "area": area, "role": "RIGHT_CHORD"},
            {"id": 3, "i": 1, "j": 3, "area": area, "role": "LEFT_DIAG"},
            {"id": 4, "i": 2, "j": 3, "area": area, "role": "RIGHT_DIAG"},
            {"id": 5, "i": 4, "j": 3, "area": area, "role": "KING_POST"},
        ],
        "E": E,
        "supports": {1: (1, 1), 2: (0, 1)},
        "load_node": 3,
    }
"""
    updated = client.post(
        "/api/workspace/run",
        json={"custom_enabled": True, "custom_code": custom_code, "message": "5-member king post"},
    ).json()
    assert updated["cal_verification"]["status"] == "VERIFICATION_PASSED"
    assert len(updated["scene"]["members"]) == 5
    assert "5-member king-post" in updated["custom_model"]["stdout"]

    # Unsafe import must fail closed without crashing the server
    bad_code = "import os\ndef build_model(inputs): return {}"
    failed = client.post(
        "/api/workspace/run",
        json={"custom_enabled": True, "custom_code": bad_code, "message": "unsafe test"},
    ).json()
    assert failed["custom_model"]["error"] is not None
    assert "Disallowed import" in failed["custom_model"]["error"]
    model_node_failed = next(n for n in failed["nodes"] if n["id"] == "MODEL")
    assert model_node_failed["state"] == "FAILED"
