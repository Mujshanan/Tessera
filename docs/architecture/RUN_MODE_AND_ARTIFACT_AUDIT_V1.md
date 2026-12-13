# Run mode, artifact status and audit manifest v1

## Separate control dimensions

\`run_mode\` labels the execution context (\`shadow\` or \`certified_pilot\`). It does not alter the deterministic engineering gate. Each item retains its independent verdict, combined with \`ABSTAIN > FAIL > PASS\`. The same scope validators and GHRS–SCALE enclosure/refinement configuration must be used in both modes.

## Certification admission

A row is \`CERTIFIED\` only if all three conditions hold:

1. \`run_mode == certified_pilot\`.
2. The exact registered \`template_id + template_version\` is approved for certified-pilot use by the trusted registry.
3. The item's final deterministic gate verdict is \`PASS\`.

Shadow rows are always \`SHADOW_ONLY\`. Pilot FAIL/ABSTAIN rows and pilot rows using an unapproved template version are \`DRAFT_UNVERIFIED\`. This helper does not approve templates; approval is an input from a trusted release/registry process, not a payload flag or ML output.

## Manifest and artifact rows

\`finalize_run\` creates per-item artifact rows and a canonical SHA-256 manifest over:
- unique run ID and run mode;
- exact template ID/version, contract hash, implementation hash and pilot-approval state;
- input hash;
- scope and slack configuration (including box radii and refinement budgets);
- each item's verdict, artifact status, retraining bucket and release-eligible quantities.

The same manifest hash is attached to every artifact row. Non-certified rows have their quantity payload withheld from release-ready rows; diagnostic values should remain in the underlying engineering evidence store, not in certified BoQ/schedule exports.

A persistent run ledger must enforce run-ID uniqueness across processes and retain immutable historical manifests. This module builds records but is not a database or a distributed uniqueness service.

## Retraining isolation

- ABSTAIN -> \`abstain_isolated\`, never eligible.
- FAIL -> \`verified_fail\`, stored separately from feasible examples.
- PASS without explicit human audit -> \`pass_pending_audit\`.
- PASS with explicit human audit -> \`retrain_eligible\`.

The bucket is a data-governance disposition, not automatic permission to train a model; dataset release still needs the organization's review process.

## Telemetry

The run summary includes coverage rate (PASS fraction), ABSTAIN rate, FAIL rate, ABSTAIN causes and human review hours. Compare these metrics by run mode and pinned template version. False-feasible rate must be calculated against adjudicated office/EoR baseline outcomes; it cannot be inferred from PASS count alone.

## Professional boundary

A certified row is a process-level computational artifact for the declared model, scope, code rules and verification evidence. It is not EoR approval, site-condition verification, construction-quality acceptance or authorization for non-routine design/site decisions. EoR sign-off remains mandatory wherever required by the project and professional process.
