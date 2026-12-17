# Tessera Engineering Template Variant Routing 0.1

## Status

Prototype contract for typed, fail-closed routing to versioned engineering template variants. This module is orchestration infrastructure; it contains no structural design equations and does not establish code compliance.

## Execution order

1. Validate the input payload against \`TemplateRunPayload\` (\`extra=forbid\`, strict identity fields, finite numeric values and non-negative finite box radii).
2. Resolve the exact (\`template_id\`, \`template_version\`) in the host-registered \`TemplateRegistry\`.
3. Resolve \`variant\` against that template's explicit allow-list.
4. Check required parameters and ensure every box-radius axis exists and is numeric.
5. Run the template-level and variant-level scope validators.
6. Only after all previous steps accept, invoke the selected variant evaluator.
7. Return the engineering disposition and hashes needed to bind the route to downstream evidence.

The payload cannot self-assert \`in_scope\`. Scope is computed by registered validators. Unknown template versions, unsupported variants, malformed inputs, scope failures, validator exceptions and evaluator exceptions return \`ABSTAIN\`; none are re-labelled as engineering \`FAIL\`.

## Registration and evidence identity

Each \`TemplateDefinition\` is registered under an exact template ID and version and requires:

- \`contract_sha256\`: hash of the canonical, approved template contract.
- \`implementation_sha256\`: hash of the selected implementation artifact set.
- An explicit map of variant IDs to required parameters, scope validators and evaluators.

A successful dispatch returns \`input_sha256\`, \`contract_sha256\` and \`implementation_sha256\`. The caller must include these values in the run manifest and CAL evidence record. Hashes supplied to the registry must be computed by the trusted build/registry process; this module validates their format but does not independently read or attest repository files.

## Verdict semantics

\`ABSTAIN > FAIL > PASS\` is implemented by \`combine_verdicts\` for aggregating required checks. Empty check collections return \`ABSTAIN\`. A PASS or FAIL engineering result requires a finite, non-negative DCR and a clause identifier. An evaluator exception is an execution/evidence problem and therefore returns ABSTAIN, not FAIL.

## Integration boundary

Call \`TemplateRegistry.dispatch\` before constructing or executing solver tasks. If it returns ABSTAIN, do not invoke the solver, center evaluator, Lipschitz refinement or artifact certification path. For a supported route, the selected template evaluator remains responsible for deterministic mechanics and check-level evidence; the downstream GHRS–SCALE gate remains responsible for enclosure/refinement and final disposition; CAL binds the route hashes and verification evidence into the run record.

The current Tessera M3 \`TrussProductionWorkflow\` is a separate truss integration fixture and does not expose a function named \`run_template_pipeline\`. This module therefore provides the reusable routing contract without pretending to be wired into that workflow. A later adapter should connect it to the template execution task graph and explicitly block downstream tasks on ABSTAIN.

## Non-goals

- No AISC, ACI or other design-code equations.
- No claim that a passing dispatch is a passing structural design.
- No automatic EoR approval or construction-document release.
- No automatic proof that declared hashes correspond to approved source files.
- No ML confidence threshold as a substitute for deterministic scope validation.
