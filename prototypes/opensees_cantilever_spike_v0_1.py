# Tessera solver adapter spike v0.1 — OpenSeesPy cantilever benchmark
# Synthetic, canonical verification fixture; not a real project or design approval.
import math, json, hashlib, sys
import openseespy.opensees as ops

E = 200e9       # Pa
I = 8.1e-6      # m^4
A = 0.01        # m^2
L = 3.0         # m
P = 10_000.0    # N, downward at free end

def sha(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def run_opensees_cantilever(n_elem):
    ops.wipe()
    ops.model("basic","-ndm",2,"-ndf",3)
    for i in range(n_elem+1):
        ops.node(i+1, L*i/n_elem, 0.0)
    ops.fix(1,1,1,1)
    ops.geomTransf("Linear",1)
    for i in range(n_elem):
        ops.element("elasticBeamColumn",i+1,i+1,i+2,A,E,I,1)
    ops.timeSeries("Linear",1)
    ops.pattern("Plain",1,1)
    ops.load(n_elem+1,0.0,-P,0.0)
    ops.constraints("Plain")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.test("NormDispIncr",1e-12,20)
    ops.algorithm("Linear")
    ops.integrator("LoadControl",1.0)
    ops.analysis("Static")
    code=ops.analyze(1)
    if code != 0:
        raise RuntimeError(f"OpenSees analysis failed: code={code}")
    ops.reactions()
    disp=ops.nodeDisp(n_elem+1,2)
    rot=ops.nodeDisp(n_elem+1,3)
    reaction=ops.nodeReaction(1,2)
    return {"n_elem":n_elem,"tip_vertical_m":disp,"tip_rotation_rad":rot,
            "support_vertical_N":reaction,"analysis_code":code}

# Independent closed-form Euler-Bernoulli cantilever reference.
delta_ref = -P*L**3/(3*E*I)
rotation_ref = -P*L**2/(2*E*I)
reaction_ref = P

results=[run_opensees_cantilever(n) for n in (1,2,4)]
for r in results:
    r["tip_deflection_abs_error_m"]=abs(r["tip_vertical_m"]-delta_ref)
    r["tip_rotation_abs_error_rad"]=abs(r["tip_rotation_rad"]-rotation_ref)
    r["reaction_abs_error_N"]=abs(r["support_vertical_N"]-reaction_ref)

# Explicit acceptance tolerances; numerical values and units remain visible.
tol_disp=1e-9
tol_rot=1e-9
tol_reaction=1e-6
assert all(x["tip_deflection_abs_error_m"] < tol_disp for x in results)
assert all(x["tip_rotation_abs_error_rad"] < tol_rot for x in results)
assert all(x["reaction_abs_error_N"] < tol_reaction for x in results)
assert all(x["tip_vertical_m"] < 0 for x in results)
assert all(x["support_vertical_N"] > 0 for x in results)

model_spec={"benchmark":"2D Euler-Bernoulli cantilever, tip point load",
            "E_Pa":E,"I_m4":I,"A_m2":A,"L_m":L,"P_N_downward":P,
            "mesh_elements":[1,2,4],"solver":"OpenSeesPy"}
record={"model":model_spec,"model_fingerprint":sha(model_spec),
        "software":{"python":sys.version.split()[0],"openseespy":"3.8.0.0"},
        "reference":{"tip_vertical_m":delta_ref,"tip_rotation_rad":rotation_ref,
                     "support_vertical_N":reaction_ref},
        "results":results,
        "acceptance":{"deflection_abs_m":tol_disp,"rotation_abs_rad":tol_rot,
                      "reaction_abs_N":tol_reaction,"passed":True}}

print(json.dumps(record,indent=2))
print("OPENSEESPY ADAPTER BENCHMARK: PASS")
ops.wipe()
