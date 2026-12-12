# Productivity Benchmark 001: Conventional AI + MCP vs Tessera + CAL

**Status:** Protocol draft; no experimental results claimed.  
**Repository:** Tessera  
**Benchmark ID:** TB-PROD-001  
**Version:** 0.1

## 1. Objective

Measure whether a governed Tessera + CAL workflow reduces the human effort and total cost required to produce an accepted, reproducible structural-engineering deliverable, compared with a conventional AI + MCP workflow.

This is a workflow-productivity experiment, not a solver-accuracy contest. Both arms must use the same engineering model, solver implementation, software versions, acceptance criteria, candidate budget and deliverable requirements wherever technically possible.

## 2. Experimental arms

### Arm A — Conventional AI + MCP

An AI agent uses the available MCP-connected engineering tools, files and scripts. It may automate model preparation, candidate generation, solver execution, result extraction and report preparation. It must use the same deterministic reference solver and independent numerical checks available to Arm B. It is not intentionally deprived of validation tools.

### Arm B — Tessera + CAL

Tessera coordinates a versioned project model, parameterized workflow, dependency tracking, solver adapters and report generation. CAL applies the declared admission, evidence and verification contracts. GHRS–SCALE controls are included only where the benchmark scenario exercises horizon/re-anchoring behaviour. The same deterministic reference solver is used.

### Fairness rule

The comparison is between workflow architecture and governance, not between a capable agent and an artificially weakened one. Record the exact agent/model, MCP servers, tools, prompts/instructions, software versions, compute environment and human interventions in both arms. If an equivalent tool is unavailable in one arm, disclose that limitation rather than silently changing the task.

## 3. Benchmark stages

### Stage 0 — Calibration task

Use the existing small 2D truss fixture (three members) as a setup and instrumentation check. It validates the run protocol, timing capture, result schema and evidence collection. It is not sufficient by itself to establish office-scale productivity.

### Stage 1 — Repeated candidate study

Run a fixed, versioned batch of 100 candidate designs on a small structural framing/truss problem. The candidate set and its ordering/seed are frozen before either arm begins. Include ordinary, near-boundary and deliberately invalid cases. Both arms receive identical candidate inputs.

### Stage 2 — Revision challenge

Apply a predeclared sequence of changes (for example, one section-property change, one geometry change and one load change). Measure how much work each arm repeats, reuses, invalidates or incorrectly retains. The expected dependency impact is specified before execution.

A larger real-office project should follow only after Stages 0–2 are reproducible.

## 4. Controls

- Same structural model, candidate inputs, units, load cases, material/section data and design criteria.
- Same exact solver and solver version; same independent reference check.
- Same machine class, resource limits and network conditions where practicable.
- Same AI model and model settings where the products permit it; otherwise record differences.
- Same task brief, output specification, time budget and access to project information.
- Same engineer skill level. Use a counterbalanced crossover: each engineer performs both arms, with task order randomized and a washout/retraining period where feasible.
- At least three independent repetitions per arm for the initial pilot; report individual runs and dispersion, not only averages.
- Freeze the benchmark inputs, acceptance tests and analysis plan before collecting comparative results.

## 5. Acceptance and quality gates

A deliverable is accepted only when it satisfies the same predeclared criteria in both arms:

1. Input and model completeness.
2. Geometry and structural-model validity.
3. Successful exact-reference analysis.
4. Independent numerical reconciliation within declared tolerances.
5. Required limit-state and design checks for the scope of the fixture.
6. Complete traceability from input revision to solver run and report.
7. No unresolved critical discrepancy or hidden abstention.
8. Required engineer review and sign-off for any claim represented as an engineering deliverable.

CAL PASS means only that the configured CAL contract passed. It does not, by itself, establish code compliance, model adequacy or professional approval. A candidate is not accepted merely because a surrogate predicts it is feasible.

## 6. Metrics

### Primary metric

**Human hours per accepted deliverable**

H_accepted = total active human minutes / (60 × number of accepted deliverables)

Count setup, prompting, data repair, model correction, verification, exception handling, report preparation and engineer review. Report role-specific time where possible.

### Secondary metrics

- Wall-clock time to first valid result and to accepted deliverable.
- Total compute cost and solver wall time.
- Number of exact solver calls and independent reference calls.
- Manual data transfers and manual corrections.
- Repeated calculations after each revision.
- Cache hits and correctly reused outputs.
- Invalid candidates stopped before expensive analysis.
- Verification defects, missed exceptions and false acceptance events.
- Abstentions, GHRS resets, fallback rate and reason codes.
- Report/evidence completeness and time to reconstruct a result.
- Engineer-rated usability, reported separately from objective measures.

### Cost-adjusted productivity

P = N_accepted / (H_human + C_compute/r + C_rework/r)

Here, r is a predeclared monetary conversion rate (currency per hour) used only to express compute and rework costs in equivalent hours. Also publish the raw components; do not hide costs inside a single score.

Relative improvement:

Delta_P = (P_Tessera / P_Control) - 1

If either arm produces zero accepted deliverables, report the outcome directly; do not calculate a misleading ratio.

## 7. Surrogate policy

The primary comparison should first run with surrogates disabled in both arms. This isolates the value of workflow orchestration, deterministic gates, provenance and revision-aware execution.

A separate ablation may enable a qualified surrogate in the Tessera arm. It must:
- Be qualified on held-out, regime-relevant data with boundary and OOD coverage.
- Use a predeclared conservative screening margin.
- Satisfy the configured strict break-even condition p_fb < p_fb_star.
- Never certify a candidate or populate the verified Pareto set from predictions alone.
- Route fallback, reset, near-boundary and shortlisted candidates to the exact reference solver.

Report the ablation separately; do not attribute surrogate acceleration to the deterministic Tessera baseline.

## 8. Required run record

Each run should record:

- Benchmark ID/version, arm, repetition, operator pseudonymous ID and start/end timestamps.
- Input dataset fingerprint and candidate IDs.
- Agent/model and settings; MCP servers/tools or Tessera build and workflow version.
- Solver and independent-reference identities/versions.
- Ruleset, acceptance-test and threshold fingerprints.
- Human intervention events and categorized active time.
- Solver calls, compute time, cache/reuse events and invalidation events.
- CAL/GHRS–SCALE dispositions and reason codes, where applicable.
- Defects, corrections, abstentions, rejected candidates and final acceptance outcome.
- Report/evidence artifact digests and engineer review status.

Hashing establishes tamper evidence for recorded artifacts; it does not make storage immutable. Preserve raw run records and document any external anchoring or retention controls.

## 9. Analysis and reporting

Publish per-run observations, medians, ranges and uncertainty. With a small pilot, treat findings as exploratory and avoid broad claims about all engineering offices. Separate:
- time saved from fewer human interventions;
- time saved from reuse/selective recomputation;
- compute saved by candidate screening;
- time spent on governance and evidence generation;
- quality and safety outcomes.

Report failures and unfavorable outcomes. Do not exclude failed or aborted runs without a predeclared reason and sensitivity analysis.

## 10. Exit criteria

The pilot is successful only if:
1. Both arms complete the same benchmark or the reason for non-completion is documented.
2. All accepted deliverables pass the same quality and review criteria.
3. Timing and cost records are complete enough to audit.
4. No critical false acceptance is observed; any such event triggers investigation and blocks a productivity claim until resolved.
5. The measured productivity difference is reported with uncertainty and limitations.

A positive result is not assumed. If Tessera's governance overhead exceeds the time saved on the small fixture, that is a valid result and helps identify the workload scale at which the architecture becomes worthwhile.

## 11. Next implementation artifacts

After protocol review, implement:
- benchmarks/productivity_001/benchmark.yaml — frozen task, arms, environment and acceptance criteria.
- benchmarks/productivity_001/run_record.schema.json — machine-readable run record.
- benchmarks/productivity_001/analyze.py — reproducible metric calculation.
- A run-capture adapter for the existing Tessera truss workflow.
- A matching manual/MCP run-capture template for Arm A.

Do not add synthetic performance numbers to the results. The first report should contain measured observations only.


## 12. Shared sweep telemetry

The compact sweep-level record is defined separately in `docs/architecture/RUN_TELEMETRY_CONTRACT_0_1.md`. Its JSON Schema is `schemas/run-telemetry-record.schema.json`; an illustrative JSON and flat CSV row are under `benchmarks/productivity_001/`.

Use the telemetry record once per sweep or candidate batch. Keep this benchmark's run record for the larger controlled experiment, including operator effort, acceptance outcomes, compute/rework cost and experimental-arm identity. The two records should share `run_id`, benchmark identity, arm, project revision and candidate-batch identifiers.

Telemetry is intentionally allowed to record unfavorable outcomes:
- Negative exact-run savings mean the workflow used more exact runs than its declared baseline; they are not malformed records.
- A fallback rate at or above break-even is recorded as a qualification failure, not rejected as telemetry.
- Escalations and surrogate false passes must remain visible in the data.
- Cross-field arithmetic consistency is enforced by `tessera_core.run_telemetry.validate_run_telemetry`; schema validation remains a separate required step.

The sample telemetry payload is illustrative and is not a measured benchmark result.
