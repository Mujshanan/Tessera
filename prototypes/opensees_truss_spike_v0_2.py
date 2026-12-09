# Tessera structural adapter v0.2 — OpenSeesPy 3-bar truss + independent direct-stiffness reference
# Synthetic benchmark only. SI units throughout.
import math, json, hashlib, sys, copy
import numpy as np
import openseespy.opensees as ops

MODEL = {
    "nodes": {1:(0.0,0.0), 2:(4.0,0.0), 3:(2.0,3.0)},
    "members": [
        {"id":1,"i":1,"j":2,"area":0.001},
        {"id":2,"i":1,"j":3,"area":0.001},
        {"id":3,"i":2,"j":3,"area":0.001},
    ],
    "E": 200e9,
    "supports": {1:(1,1), 2:(0,1)},
    "load_node": 3,
}
TOL = {"disp_m":1e-10, "force_N":1e-5, "reaction_N":1e-5}

def validate_model(model, load_N):
    nodes = model["nodes"]; members = model["members"]
    if not nodes or len(nodes) < 2: raise ValueError("MODEL_INVALID: insufficient nodes")
    if not math.isfinite(model["E"]) or model["E"] <= 0: raise ValueError("MATERIAL_INVALID: E must be positive finite")
    ids = [m["id"] for m in members]
    if len(ids) != len(set(ids)): raise ValueError("ELEMENT_ID_DUPLICATE")
    if not members: raise ValueError("MODEL_INVALID: no members")
    for m in members:
        if m["i"] not in nodes or m["j"] not in nodes or m["i"] == m["j"]:
            raise ValueError(f"ELEMENT_CONNECTIVITY_INVALID: {m['id']}")
        if not math.isfinite(m["area"]) or m["area"] <= 0:
            raise ValueError(f"SECTION_INVALID: member {m['id']} area must be positive finite")
    if model["load_node"] not in nodes: raise ValueError("LOAD_NODE_UNKNOWN")
    if not math.isfinite(load_N): raise ValueError("LOAD_INVALID")
    # All nodes must be connected to the structural graph.
    reached = {next(iter(nodes))}
    changed = True
    while changed:
        changed = False
        for m in members:
            if m["i"] in reached and m["j"] not in reached: reached.add(m["j"]); changed=True
            if m["j"] in reached and m["i"] not in reached: reached.add(m["i"]); changed=True
    if reached != set(nodes): raise ValueError("DISCONNECTED_MODEL")
    # Assemble global stiffness and test constrained-system rank before invoking solver.
    node_ids = sorted(nodes); dof = {n:(2*i,2*i+1) for i,n in enumerate(node_ids)}
    K = np.zeros((2*len(node_ids),2*len(node_ids)))
    for m in members:
        xi,yi=nodes[m["i"]]; xj,yj=nodes[m["j"]]
        dx,dy=xj-xi,yj-yi; L=math.hypot(dx,dy)
        if L <= 0: raise ValueError("ZERO_LENGTH_MEMBER")
        c,s=dx/L,dy/L; k=model["E"]*m["area"]/L
        ke=k*np.array([[c*c,c*s,-c*c,-c*s],[c*s,s*s,-c*s,-s*s],[-c*c,-c*s,c*c,c*s],[-c*s,-s*s,c*s,s*s]])
        ix,iy=dof[m["i"]]; jx,jy=dof[m["j"]]; ixv=[ix,iy,jx,jy]
        K[np.ix_(ixv,ixv)] += ke
    fixed=[]
    for nid,fixity in model["supports"].items():
        if nid not in nodes: raise ValueError("SUPPORT_NODE_UNKNOWN")
        for d,flag in enumerate(fixity):
            if flag: fixed.append(dof[nid][d])
    free=[i for i in range(K.shape[0]) if i not in fixed]
    if np.linalg.matrix_rank(K[np.ix_(free,free)], tol=max(np.linalg.norm(K,2),1.0)*1e-12) < len(free):
        raise ValueError("UNSTABLE_OR_MECHANISM")
    return node_ids, dof, K, fixed, free

def direct_stiffness(model, load_N):
    node_ids,dof,K,fixed,free=validate_model(model,load_N)
    F=np.zeros(K.shape[0]); F[dof[model["load_node"]][1]]=-float(load_N)
    u=np.zeros(K.shape[0]); u[free]=np.linalg.solve(K[np.ix_(free,free)],F[free])
    R=K@u-F
    axial={}
    for m in model["members"]:
        xi,yi=model["nodes"][m["i"]]; xj,yj=model["nodes"][m["j"]]
        dx,dy=xj-xi,yj-yi; L=math.hypot(dx,dy); c,s=dx/L,dy/L
        ix,iy=dof[m["i"]]; jx,jy=dof[m["j"]]
        extension=np.dot(np.array([-c,-s,c,s]),u[[ix,iy,jx,jy]])
        axial[m["id"]]=model["E"]*m["area"]/L*extension # tension positive
    disp={n:(float(u[dof[n][0]]),float(u[dof[n][1]])) for n in node_ids}
    reactions={n:(float(R[dof[n][0]]),float(R[dof[n][1]])) for n in node_ids}
    return {"displacements":disp,"reactions":reactions,"axial_forces":axial,"K":K}

def run_opensees(model, load_N):
    validate_model(model,load_N)
    ops.wipe()
    ops.model("basic","-ndm",2,"-ndf",2)
    for nid,(x,y) in model["nodes"].items(): ops.node(nid,x,y)
    for nid,fixity in model["supports"].items(): ops.fix(nid,*fixity)
    ops.uniaxialMaterial("Elastic",1,model["E"])
    for m in model["members"]:
        ops.element("truss",m["id"],m["i"],m["j"],m["area"],1)
    ops.timeSeries("Linear",1); ops.pattern("Plain",1,1)
    ops.load(model["load_node"],0.0,-float(load_N))
    ops.constraints("Transformation"); ops.numberer("RCM"); ops.system("BandGeneral")
    ops.test("NormDispIncr",1e-12,20); ops.algorithm("Linear")
    ops.integrator("LoadControl",1.0); ops.analysis("Static")
    ok=ops.analyze(1)
    if ok != 0: raise RuntimeError(f"OPENSEES_ANALYSIS_FAILED: code {ok}")
    ops.reactions()
    disp={n:(float(ops.nodeDisp(n,1)),float(ops.nodeDisp(n,2))) for n in model["nodes"]}
    reactions={n:(float(ops.nodeReaction(n,1)),float(ops.nodeReaction(n,2))) for n in model["nodes"]}
    axial={}
    for m in model["members"]:
        response=ops.eleResponse(m["id"],"axialForce")
        if response is None or len(response)==0:
            raise RuntimeError(f"AXIAL_FORCE_RESPONSE_UNAVAILABLE: element {m['id']}")
        axial[m["id"]]=float(response[0])
    ops.wipe()
    return {"displacements":disp,"reactions":reactions,"axial_forces":axial}

def compare_case(load_N):
    ref=direct_stiffness(MODEL,load_N)
    got=run_opensees(MODEL,load_N)
    disp_err=max(abs(got["displacements"][n][d]-ref["displacements"][n][d]) for n in MODEL["nodes"] for d in (0,1))
    react_err=max(abs(got["reactions"][n][d]-ref["reactions"][n][d]) for n in MODEL["nodes"] for d in (0,1))
    axial_err=max(abs(got["axial_forces"][e]-ref["axial_forces"][e]) for e in ref["axial_forces"])
    assert disp_err <= TOL["disp_m"], (disp_err,got["displacements"],ref["displacements"])
    assert react_err <= TOL["reaction_N"], (react_err,got["reactions"],ref["reactions"])
    assert axial_err <= TOL["force_N"], (axial_err,got["axial_forces"],ref["axial_forces"])
    # Independent statics expectations: 50 kN reactions; diagonals compression; bottom chord tension.
    assert abs(ref["reactions"][1][1]-load_N/2) < 1e-7
    assert abs(ref["reactions"][2][1]-load_N/2) < 1e-7
    assert ref["axial_forces"][1] > 0 and ref["axial_forces"][2] < 0 and ref["axial_forces"][3] < 0
    return {"load_N":load_N,"max_displacement_error_m":disp_err,"max_reaction_error_N":react_err,
            "max_member_force_error_N":axial_err,"reference_displacements_m":ref["displacements"],
            "reference_reactions_N":ref["reactions"],"reference_member_axial_forces_N":ref["axial_forces"]}

# Baseline and scaled-load runs.
results=[compare_case(100_000.0),compare_case(125_000.0)]
# Negative tests: invalid section, invalid modulus, disconnected topology, unknown load node, mechanism.
def must_reject(label, model, load):
    try: validate_model(model,load)
    except ValueError as e: return {"test":label,"rejected":True,"reason":str(e)}
    raise AssertionError(f"Negative test was not rejected: {label}")

bad_area=copy.deepcopy(MODEL); bad_area["members"][0]["area"]=0.0
bad_E=copy.deepcopy(MODEL); bad_E["E"]=-1.0
disconnected=copy.deepcopy(MODEL); disconnected["nodes"][4]=(9.0,9.0)
unknown_load=copy.deepcopy(MODEL); unknown_load["load_node"]=99
mechanism=copy.deepcopy(MODEL); mechanism["members"]=mechanism["members"][:2]
negative=[
    must_reject("zero_area",bad_area,100_000),
    must_reject("negative_E",bad_E,100_000),
    must_reject("disconnected_node",disconnected,100_000),
    must_reject("unknown_load_node",unknown_load,100_000),
    must_reject("unstable_two_member_triangle",mechanism,100_000),
]
fingerprint=hashlib.sha256(json.dumps(MODEL,sort_keys=True).encode()).hexdigest()
assert len(results)==2 and all(x["rejected"] for x in negative)
print("OpenSeesPy:", getattr(__import__("openseespy"),"__version__","version not exposed"))
print("Python:",sys.version.split()[0])
print("Model fingerprint:",fingerprint)
print(json.dumps({"benchmark_results":results,"negative_tests":negative,"tolerances":TOL},indent=2))
print("THREE-MEMBER TRUSS BENCHMARK: PASS")
