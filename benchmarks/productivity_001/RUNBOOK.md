# TB-PROD-001 execution runbook

## Scope and safety boundary

The current fixture is a three-member, linear-elastic 2D truss. It tests project capture, model validation, OpenSeesPy execution, independent direct-stiffness reconciliation, evidence generation and report preparation.

It does **not** implement member resistance, buckling design, connection design, code-combination checks or professional certification. A computationally verified candidate is not automatically an accepted engineering design. The engineer must separately review outputs and enter the accepted-deliverable count.

The generated stress stratum is called `near_degenerate_geometry`; it is not a structural utilization boundary. Do not describe it as a code-limit-state test.

## Install

From the repository root:

```bash
python -m pip install -e ".[test,cal]"
python -m pytest -q
```

## Stage 0 — one-case calibration

Generate one ordinary candidate:

```bash
python -m benchmarks.productivity_001.make_candidates --count 1 --output /tmp/tb-prod-001-stage0.json
```

Run the Tessera treatment arm. Enter measured active human minutes, actual compute/rework cost, and the number of outputs that have completed engineer review. For a pure instrumentation run, accepted deliverables should normally be zero:

```bash
python -m benchmarks.productivity_001.run_truss_batch \
  --candidates /tmp/tb-prod-001-stage0.json \
  --human-minutes 0 \
  --accepted-deliverables 0 \
  --compute-cost 0 \
  --rework-cost 0 \
  --currency USD \
  --operator-id OP-01 \
  --results-output /tmp/tb-prod-001-stage0-results.json \
  --record-output /tmp/tb-prod-001-treatment.jsonl
```

The zero human-time value is appropriate only if no human setup, prompting, monitoring, correction or review time was spent. Otherwise enter the measured time. Do not use zero as a convenience.

## Stage 1 — frozen 100-case candidate set

Generate the deterministic dataset. Preserve the resulting file unchanged for both experimental arms:

```bash
python -m benchmarks.productivity_001.make_candidates --count 100 --seed 20261210 --output /tmp/tb-prod-001-candidates-v0.1.json
```

The set contains 90 ordinary cases, 5 near-degenerate geometry stress cases and 5 deliberately invalid zero-area cases. Both arms must receive this exact file and candidate order.

Run Tessera treatment:

```bash
python -m benchmarks.productivity_001.run_truss_batch \
  --candidates /tmp/tb-prod-001-candidates-v0.1.json \
  --human-minutes <measured-active-minutes> \
  --accepted-deliverables <engineer-reviewed-accepted-outputs> \
  --compute-cost <measured-compute-cost> \
  --rework-cost <measured-rework-cost> \
  --currency USD \
  --operator-id OP-01 \
  --results-output /tmp/tb-prod-001-treatment-results.json \
  --record-output /tmp/tb-prod-001-treatment.jsonl
```

The runner records a candidate as a correct outcome if a valid case completes the computational workflow or a deliberately invalid case is rejected by the workflow. Expected rejection of an invalid candidate is not a failed batch. Candidate computational completion and engineer-accepted deliverables are recorded separately.

## Conventional AI + MCP control arm

Do not run the Tessera batch runner with a `control` label. The runner is deliberately treatment-only so it cannot misrepresent Tessera execution as a conventional MCP control.

For the control arm, use the same candidate JSON, reference solver, independent direct-stiffness check, task brief, deliverable requirements and machine class. Capture a JSONL record matching `run_record.schema.json`. Measure active human time and costs using the same definitions. Record agent/model, MCP servers, tool versions, exact solver calls, corrections, rejected cases and report/evidence outcomes. If the control uses different implementation details, disclose them.

## Analyze records

Combine the control and treatment JSONL records into one file, one JSON object per line, then run:

```bash
python -m benchmarks.productivity_001.analyze /tmp/tb-prod-001-combined.jsonl --output /tmp/tb-prod-001-summary.json
```

The analyzer reports descriptive statistics only. A critical false acceptance blocks a productivity claim. Small pilot results are exploratory and must be reported with individual run records and limitations.

## Stage 2 — revision challenge

Not yet automated by this runner. It must be implemented as a separate paired workflow: change section area, geometry and load one at a time; verify expected dependency invalidation; record reused and recomputed tasks; compare the resulting outputs against a clean full recomputation. Do not infer revision productivity from the 100-candidate batch.
