# Tessera v0.3 — actual OpenSeesPy task inside the existing dependency-aware workflow engine
# Uses the previously executed DurableWorkflow / TaskDef / ExecutionLedger implementation.
import importlib.util, copy, hashlib, json
from pathlib import Path

module_path = Path("src/tessera_adapters/opensees_truss.py")
spec = importlib.util.spec_from_file_location("tessera_opensees_truss_v03", module_path)
adapter = importlib.util.module_from_spec(spec); spec.loader.exec_module(adapter)

base_model = {
    "nodes": {1:(0.0,0.0), 2:(4.0,0.0), 3:(2.0,3.0)},
    "members": [
        {"id":1,"i":1,"j":2,"area":0.001},
        {"id":2,"i":1,"j":3,"area":0.001},
        {"id":3,"i":2,"j":3,"area":0.001},
    ],
    "E":200e9, "supports":{1:(1,1),2:(0,1)}, "load_node":3
}
counts = {"input":0,"opensees":0,"reference":0,"cal":0,"evidence":0,"report":0,"beam":0}
def counted(name, fn):
    def handler(ctx):
        counts[name] += 1
        return fn(ctx)
    return handler

def get_input(ctx): return ctx["inputs"]
def do_solver(ctx):
    p=ctx["upstream"]["INPUT"]
    return adapter.run_opensees(p["model"],p["load_N"])
def do_reference(ctx):
    p=ctx["upstream"]["INPUT"]
    return adapter.direct_stiffness(p["model"],p["load_N"])
def do_cal(ctx):
    s=ctx["upstream"]["OPENSEES"]; r=ctx["upstream"]["REFERENCE"]
    de=max(abs(s["displacements"][n][d]-r["displacements"][n][d]) for n in r["displacements"] for d in (0,1))
    re=max(abs(s["reactions"][n][d]-r["reactions"][n][d]) for n in r["reactions"] for d in (0,1))
    fe=max(abs(s["axial_forces"][e]-r["axial_forces"][e]) for e in r["axial_forces"])
    passed=(de<=1e-10 and re<=1e-5 and fe<=1e-5)
    if not passed: raise AssertionError("CAL structural comparison failed")
    return {"status":"VERIFICATION_PASSED","max_displacement_error_m":de,
            "max_reaction_error_N":re,"max_member_force_error_N":fe}
def do_evidence(ctx):
    check=ctx["upstream"]["CAL"]
    body={"schema":"CAL-STRUCTURAL-EVIDENCE-v0.1","status":check["status"],"checks":check}
    digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {**body,"evidence_sha256":digest}
def do_report(ctx):
    ev=ctx["upstream"]["EVIDENCE"]
    return {"release_status":"READY_FOR_ENGINEER_REVIEW","evidence_sha256":ev["evidence_sha256"]}
def do_beam(ctx): return {"schedule_id":"BEAM-SCHEDULE-UNCHANGED","status":"CURRENT"}

wf_struct=DurableWorkflow()
wf_struct.add(TaskDef("INPUT","structural_input_snapshot","1","python-env",
    {"model":base_model,"load_N":100_000.0},counted("input",get_input)))
wf_struct.add(TaskDef("OPENSEES","openseespy_truss_analysis","0.2","openseespy-env",
    {"adapter":"src/tessera_adapters/opensees_truss.py"},counted("opensees",do_solver)))
wf_struct.add(TaskDef("REFERENCE","independent_direct_stiffness","0.1","numpy-env",
    {"reference":"independent-stiffness-v1"},counted("reference",do_reference)))
wf_struct.add(TaskDef("CAL","cal_solver_reconciliation","0.1","cal-rules-v1",
    {"disp_tol_m":1e-10,"reaction_tol_N":1e-5,"force_tol_N":1e-5},counted("cal",do_cal)))
wf_struct.add(TaskDef("EVIDENCE","cal_evidence_record","0.1","cal-core-v1",
    {"hash":"sha256"},counted("evidence",do_evidence)))
wf_struct.add(TaskDef("REPORT","engineering_run_report","0.1","report-env",
    {"approval":"engineer-required"},counted("report",do_report)))
wf_struct.add(TaskDef("BEAM","unrelated_beam_schedule","1","report-env",
    {"beam_id":"B-01"},counted("beam",do_beam)))
for a,b in [("INPUT","OPENSEES"),("INPUT","REFERENCE"),("OPENSEES","CAL"),
            ("REFERENCE","CAL"),("CAL","EVIDENCE"),("EVIDENCE","REPORT")]:
    wf_struct.depends(a,b)

run1=wf_struct.run("STRUCT-RUN-001")
assert all(v=="SUCCEEDED" for v in run1.values())
first_counts=dict(counts)
run2=wf_struct.run("STRUCT-RUN-002")
assert all(v=="SUCCEEDED" for v in run2.values())
assert counts==first_counts, "identical structural run should be fully cached"

# Change only the load. Solver, independent reference, CAL, evidence and report must rerun.
wf_struct.tasks["INPUT"].static_inputs={"model":base_model,"load_N":125_000.0}
run3=wf_struct.run("STRUCT-RUN-003")
assert all(v=="SUCCEEDED" for v in run3.values())
assert counts["opensees"]==first_counts["opensees"]+1
assert counts["reference"]==first_counts["reference"]+1
assert counts["cal"]==first_counts["cal"]+1
assert counts["evidence"]==first_counts["evidence"]+1
assert counts["report"]==first_counts["report"]+1
assert counts["beam"]==first_counts["beam"], "unrelated branch must remain cached"

# Fail-closed test: invalid section area must stop solver/reference and block CAL/evidence/report.
bad_model=copy.deepcopy(base_model); bad_model["members"][0]["area"]=0.0
wf_bad=DurableWorkflow()
wf_bad.add(TaskDef("INPUT","bad_model_snapshot","1","python-env",{"model":bad_model,"load_N":100_000.0},lambda c:c["inputs"]))
wf_bad.add(TaskDef("OPENSEES","openseespy","0.2","openseespy-env",{},lambda c:adapter.run_opensees(c["upstream"]["INPUT"]["model"],c["upstream"]["INPUT"]["load_N"])))
wf_bad.add(TaskDef("REFERENCE","reference","0.1","numpy-env",{},lambda c:adapter.direct_stiffness(c["upstream"]["INPUT"]["model"],c["upstream"]["INPUT"]["load_N"])))
wf_bad.add(TaskDef("CAL","cal","0.1","cal-rules-v1",{},lambda c:{"status":"SHOULD_NOT_RUN"}))
wf_bad.add(TaskDef("EVIDENCE","evidence","0.1","cal-core-v1",{},lambda c:{"status":"SHOULD_NOT_RUN"}))
wf_bad.add(TaskDef("REPORT","report","0.1","report-env",{},lambda c:{"status":"SHOULD_NOT_RUN"}))
for a,b in [("INPUT","OPENSEES"),("INPUT","REFERENCE"),("OPENSEES","CAL"),("REFERENCE","CAL"),("CAL","EVIDENCE"),("EVIDENCE","REPORT")]:
    wf_bad.depends(a,b)
bad_run=wf_bad.run("STRUCT-RUN-INVALID")
assert wf_bad.tasks["OPENSEES"].state=="FAILED"
assert wf_bad.tasks["REFERENCE"].state=="FAILED"
assert wf_bad.tasks["CAL"].state=="BLOCKED"
assert wf_bad.tasks["EVIDENCE"].state=="BLOCKED"
assert wf_bad.tasks["REPORT"].state=="BLOCKED"

print(json.dumps({
    "run_1":run1,"run_2_identical":run2,"run_3_load_revision":run3,
    "handler_counts":counts,"unrelated_beam_cached":counts["beam"]==first_counts["beam"],
    "invalid_run":bad_run,
    "invalid_run_states":{k:wf_bad.tasks[k].state for k in wf_bad.tasks},
    "latest_evidence_hash":wf_struct.tasks["EVIDENCE"].output["evidence_sha256"],
    "latest_report":wf_struct.tasks["REPORT"].output
},indent=2))
print("REAL SOLVER -> INDEPENDENT REFERENCE -> CAL -> EVIDENCE -> REPORT: PASS")
print("FAIL-CLOSED PROPAGATION: PASS")
