"""Tessera OpenSeesPy 2D truss adapter.

SI units. Provides model validation, OpenSeesPy execution and an independent
direct-stiffness reference implementation for benchmark verification.
This module does not perform design-code checks or certify physical adequacy.
"""
import math
import numpy as np
import openseespy.opensees as ops


def validate_model(model, load_N):
    nodes = model["nodes"]
    members = model["members"]
    if not nodes or len(nodes) < 2:
        raise ValueError("MODEL_INVALID: insufficient nodes")
    if not math.isfinite(model["E"]) or model["E"] <= 0:
        raise ValueError("MATERIAL_INVALID: E must be positive finite")
    ids = [m["id"] for m in members]
    if len(ids) != len(set(ids)):
        raise ValueError("ELEMENT_ID_DUPLICATE")
    if not members:
        raise ValueError("MODEL_INVALID: no members")
    for m in members:
        if m["i"] not in nodes or m["j"] not in nodes or m["i"] == m["j"]:
            raise ValueError(f"ELEMENT_CONNECTIVITY_INVALID: {m['id']}")
        if not math.isfinite(m["area"]) or m["area"] <= 0:
            raise ValueError(f"SECTION_INVALID: member {m['id']} area must be positive finite")
    if model["load_node"] not in nodes:
        raise ValueError("LOAD_NODE_UNKNOWN")
    if not math.isfinite(load_N):
        raise ValueError("LOAD_INVALID")

    reached = {next(iter(nodes))}
    changed = True
    while changed:
        changed = False
        for m in members:
            if m["i"] in reached and m["j"] not in reached:
                reached.add(m["j"]); changed = True
            if m["j"] in reached and m["i"] not in reached:
                reached.add(m["i"]); changed = True
    if reached != set(nodes):
        raise ValueError("DISCONNECTED_MODEL")

    node_ids = sorted(nodes)
    dof = {n: (2*i, 2*i+1) for i, n in enumerate(node_ids)}
    K = np.zeros((2*len(node_ids), 2*len(node_ids)))
    for m in members:
        xi, yi = nodes[m["i"]]; xj, yj = nodes[m["j"]]
        dx, dy = xj-xi, yj-yi
        L = math.hypot(dx, dy)
        if L <= 0:
            raise ValueError("ZERO_LENGTH_MEMBER")
        c, s = dx/L, dy/L
        k = model["E"]*m["area"]/L
        ke = k*np.array([
            [c*c,c*s,-c*c,-c*s], [c*s,s*s,-c*s,-s*s],
            [-c*c,-c*s,c*c,c*s], [-c*s,-s*s,c*s,s*s]
        ])
        ix, iy = dof[m["i"]]; jx, jy = dof[m["j"]]
        idx = [ix, iy, jx, jy]
        K[np.ix_(idx, idx)] += ke

    fixed = []
    for nid, fixity in model["supports"].items():
        if nid not in nodes:
            raise ValueError("SUPPORT_NODE_UNKNOWN")
        for d, flag in enumerate(fixity):
            if flag:
                fixed.append(dof[nid][d])
    free = [i for i in range(K.shape[0]) if i not in fixed]
    if not free:
        raise ValueError("MODEL_INVALID: no free degrees of freedom")
    scale = max(np.linalg.norm(K, 2), 1.0)
    if np.linalg.matrix_rank(K[np.ix_(free, free)], tol=scale*1e-12) < len(free):
        raise ValueError("UNSTABLE_OR_MECHANISM")
    return node_ids, dof, K, fixed, free


def direct_stiffness(model, load_N):
    node_ids, dof, K, fixed, free = validate_model(model, load_N)
    F = np.zeros(K.shape[0])
    F[dof[model["load_node"]][1]] = -float(load_N)
    u = np.zeros(K.shape[0])
    u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])
    R = K @ u - F
    axial = {}
    for m in model["members"]:
        xi, yi = model["nodes"][m["i"]]; xj, yj = model["nodes"][m["j"]]
        dx, dy = xj-xi, yj-yi
        L = math.hypot(dx, dy); c, s = dx/L, dy/L
        ix, iy = dof[m["i"]]; jx, jy = dof[m["j"]]
        extension = np.dot(np.array([-c,-s,c,s]), u[[ix,iy,jx,jy]])
        axial[m["id"]] = model["E"]*m["area"]/L*extension
    return {
        "displacements": {n: (float(u[dof[n][0]]), float(u[dof[n][1]])) for n in node_ids},
        "reactions": {n: (float(R[dof[n][0]]), float(R[dof[n][1]])) for n in node_ids},
        "axial_forces": axial,
    }


def run_opensees(model, load_N):
    validate_model(model, load_N)
    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 2)
        for nid, (x, y) in model["nodes"].items():
            ops.node(nid, x, y)
        for nid, fixity in model["supports"].items():
            ops.fix(nid, *fixity)
        ops.uniaxialMaterial("Elastic", 1, model["E"])
        for m in model["members"]:
            ops.element("truss", m["id"], m["i"], m["j"], m["area"], 1)
        ops.timeSeries("Linear", 1); ops.pattern("Plain", 1, 1)
        ops.load(model["load_node"], 0.0, -float(load_N))
        ops.constraints("Transformation"); ops.numberer("RCM")
        ops.system("BandGeneral"); ops.test("NormDispIncr", 1e-12, 20)
        ops.algorithm("Linear"); ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        code = ops.analyze(1)
        if code != 0:
            raise RuntimeError(f"OPENSEES_ANALYSIS_FAILED: code {code}")
        ops.reactions()
        displacements = {
            n: (float(ops.nodeDisp(n, 1)), float(ops.nodeDisp(n, 2)))
            for n in model["nodes"]
        }
        reactions = {
            n: (float(ops.nodeReaction(n, 1)), float(ops.nodeReaction(n, 2)))
            for n in model["nodes"]
        }
        axial = {}
        for m in model["members"]:
            response = ops.eleResponse(m["id"], "axialForce")
            if response is None or len(response) == 0:
                raise RuntimeError(f"AXIAL_FORCE_RESPONSE_UNAVAILABLE: element {m['id']}")
            axial[m["id"]] = float(response[0])
        return {"displacements": displacements, "reactions": reactions, "axial_forces": axial}
    finally:
        ops.wipe()


def compare_solvers(model, load_N, displacement_tolerance=1e-10,
                    force_tolerance=1e-5, reaction_tolerance=1e-5):
    reference = direct_stiffness(model, load_N)
    solver = run_opensees(model, load_N)
    displacement_error = max(
        abs(solver["displacements"][n][d] - reference["displacements"][n][d])
        for n in model["nodes"] for d in (0, 1)
    )
    reaction_error = max(
        abs(solver["reactions"][n][d] - reference["reactions"][n][d])
        for n in model["nodes"] for d in (0, 1)
    )
    force_error = max(
        abs(solver["axial_forces"][e] - reference["axial_forces"][e])
        for e in reference["axial_forces"]
    )
    # NumPy scalar comparisons can produce np.bool_; normalize the public
    # result contract to a built-in bool for stable JSON/API behavior.
    passed = bool(
        displacement_error <= displacement_tolerance
        and reaction_error <= reaction_tolerance
        and force_error <= force_tolerance
    )
    return {
        "passed": passed,
        "max_displacement_error_m": displacement_error,
        "max_reaction_error_N": reaction_error,
        "max_member_force_error_N": force_error,
        "reference": reference,
        "opensees": solver,
    }
