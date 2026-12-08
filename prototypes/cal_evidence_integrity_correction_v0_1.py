# CAL evidence integrity correction
# The regression test exposed a genuine defect: validity was appended AFTER hashing.
# Include every persisted field in the hash, then regenerate the evidence records.
def make_evidence(model, rows):
    evidence = {}
    for e in model["elements"]:
        row = rows[e["id"]]
        payload = {"project_id":model["project_id"], "model_id":model["model_id"], "revision":model["revision"],
                   "element_id":e["id"], "input_fingerprint":geometry_fingerprint(e, model["units"]),
                   "source_fingerprint":digest({"source":e["source"], "material_ref":e["material_ref"]}),
                   "engine":ENGINE_VERSION, "rule":RULE_ID, "result_m3":row["volume_m3"],
                   "validity":"VALID"}
        payload["integrity_hash"] = digest(payload)
        evidence[e["id"]] = payload
    return evidence

old_evidence = make_evidence(REV_A, rows_A)
new_evidence = make_evidence(REV_B, rows_B)
print("Evidence hashing corrected; regenerated Revision A and B evidence records.")
