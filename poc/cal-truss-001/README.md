# CAL-TRUSS-001 — Certified Automation Loop PoC

**Status:** Specification scaffold; not an engineering tool or certificate.  
**Repository:** Tessera  
**Branch:** `poc/cal-truss-001`  
**Benchmark identity:** CAL-TRUSS-001 (distinct from SBM-01 and the unavailable Entry 001).

## Objective

Demonstrate one end-to-end, auditable workflow for a narrowly scoped, three-member, pin-jointed steel truss:

1. Accept a structured or natural-language task.
2. Decompose it into atomic tasks with explicit contracts.
3. Validate inputs deterministically.
4. Build and solve the declared structural idealization.
5. Design/check members against a locked code basis.
6. Independently verify selected claims.
7. Generate reproducible documents and an evidence ledger.
8. Abstain or escalate whenever an obligation is unmet.

ML is advisory only. It may classify intent or propose a template; it cannot calculate, approve, waive a check, or certify an engineering claim.

## Non-goals

- Full building design or automatic professional sign-off.
- General-purpose structural analysis.
- Claiming physical safety from a pin-jointed idealization alone.
- Claiming code compliance before the code edition, National Annex, material rules, section data and scope are fixed.
- Reconstructing or reusing the lost Entry 001 benchmark.
- Treating CAL-TRUSS-001 as SBM-01. These are separate benchmark identities and artifact lineages.

## Workflow

`INTAKE → DECOMPOSE → VALIDATE → MODEL → ANALYZE → DESIGN → VERIFY → DOCUMENT → RELEASE / ABSTAIN`

| Stage | Authority | Required evidence |
|---|---|---|
| Intake and intent classification | ML proposal + deterministic schema | Raw request, classifier version, proposed task type |
| Task decomposition | CAL orchestrator | Atomic task graph and task contracts |
| Input validation | Deterministic validator | Schema version, normalized inputs, validation results |
| Model construction | Deterministic engineering code | Geometry, nodes, members, supports, loads, units, idealization |
| Structural analysis | Declared solver | Solver/version, model hash, solution, convergence/status |
| Member design | Code implementation | Locked code basis, material/section source, governing checks |
| Independent verification | Separate verifier | Independently computed checks and tolerances |
| Governance | GHRS–SCALE adapter | Gate decisions, failure category, evidence references |
| Documentation | Deterministic renderer | Template/version, source evidence IDs, output hashes |
| Human judgment | Engineer | Explicit review decision and scope |

## Task contract

Each atomic task conforms to `task-contract.schema.json` and records:
- input and output references;
- preconditions and constraints;
- authorized executor;
- verification obligations;
- failure and escalation policy;
- software/template/code-basis versions.

A successful execution is not a successful verification. A successful verification of one task does not certify downstream tasks (no authority inheritance).

## Benchmark definition — deliberately not yet populated

The benchmark is a three-member, pin-jointed triangular truss. Before any engineering result is generated, a benchmark owner must approve and freeze:
- node coordinates and units;
- member connectivity and orientation;
- support constraints;
- load cases, magnitudes, directions and units;
- steel grade and material properties;
- section catalogue, source, edition and completeness;
- design code edition and National Annex;
- applicable design checks and explicit exclusions;
- solver and verifier tolerances.

No default dimensions, loads, section properties or material values are silently assumed. Until these inputs are frozen with provenance, the benchmark status is **SPECIFICATION_INCOMPLETE** and no design certificate may be issued.

## Verification independence

The verifier must not merely call the solver's internal result routine. The initial verifier should independently check:
- global force and moment equilibrium;
- support reactions;
- member axial-force equilibrium at joints;
- consistency of units and sign conventions;
- selected member resistance calculations using independently implemented formulas or a separately validated implementation;
- optimization selection by exhaustive enumeration of the frozen catalogue.

Numerical tolerances must be stated before test execution. A verifier disagreement blocks release.

## Release states

- `CERTIFIED_WITHIN_SCOPE`: every required obligation passed, with scope and assumptions stated.
- `ABSTAINED`: required evidence unavailable, incomplete or outside validated capability.
- `REJECTED`: input or design violates a declared requirement.
- `HUMAN_REVIEW_REQUIRED`: professional judgment or an unsupported assumption is involved.

These states describe the PoC workflow, not statutory certification or professional approval.

## Required outputs

- `design_report.pdf`
- `structural_calculations.pdf`
- `steel_schedule.xlsx`
- `boq.xlsx`
- `verification_report.pdf`
- `evidence.json`
- `audit_log.json`

Every output must identify the benchmark revision, normalized input hash, code basis, software versions, template version, verification outcome and evidence references.

## Acceptance gates

1. Same frozen inputs and versions produce reproducible normalized results.
2. Invalid or incomplete inputs cannot reach analysis.
3. Solver failure cannot be represented as a passing result.
4. Independent equilibrium checks pass within predeclared tolerances.
5. Catalogue optimization is exhaustive over the frozen catalogue.
6. Any verifier disagreement blocks release.
7. A changed input invalidates dependent evidence and generated outputs.
8. Every released document is traceable to its source inputs and evidence.
9. ML cannot change engineering values, bypass a failed gate or promote an abstention.
10. Unsupported connection, detailing, stability or code assumptions are disclosed and escalated.

## Implementation sequence

**Increment 1 — contracts and benchmark provenance:** this scaffold, schema, acceptance tests.  
**Increment 2 — deterministic model and solver:** only after benchmark inputs are frozen.  
**Increment 3 — independent verifier and design checks:** separately implemented and tested.  
**Increment 4 — CAL orchestration, MCP and optional small classifier.**  
**Increment 5 — deterministic documents, evidence ledger and adversarial failure tests.

## Current limitation

This branch contains a specification scaffold only. No solver, code-check engine, section catalogue, trained classifier, verified benchmark dataset, or engineering certificate is included yet.
