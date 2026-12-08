# Tessera / CAL — Project Engineering Graph (PEG)
Version: 0.1
Status: Architecture baseline — proposed, not yet implemented or validated

## Product objective
A general-purpose engineering production and automation platform. A villa is a demonstration case, not a product boundary. The platform coordinates parametrisation, model generation, engineering workflows, analysis, optimisation, integration, verification, revision propagation and documentation.

## Core architectural rule
Every material engineering output must be traceable to its source inputs, parameters, rules, software/tool operation, upstream outputs and approval state. Changes must invalidate affected downstream results; unaffected results may be retained only when their dependency fingerprints remain valid.

## System boundaries
- Tessera: project orchestration, integrations, execution, workflow UI/API, adapters and delivery coordination.
- Project Engineering Graph (PEG): canonical project objects, relationships, dependencies, versions and provenance.
- Parametric engine: variables, constraints, parameter sets, geometry/model generation and controlled regeneration.
- Workflow engine: executable task graph, preconditions, execution, retries, caching, failure states and dependency invalidation.
- Specialist tools: authoritative domain calculations and production (e.g. structural solvers and BIM/CAD applications).
- Optimisation: proposes candidate parameter sets and evaluates declared objectives/constraints; never self-certifies candidates.
- CAL: input validation, independent verification, evidence, audit, status/abstention and approval gates.
- Documentation engine: derives drawings, schedules, quantities, calculations and reports from controlled project data and verified outputs.
- Engineer: retains professional judgement and approval authority.

## PEG object classes
1. Project and revision
2. Source artifact (IFC, DXF, RVT export, spreadsheet, PDF, specification, manual input)
3. Engineering entity (site, storey, grid, node, member, panel, support, load, material, section, connection, foundation, etc.)
4. Parameter and parameter set
5. Constraint, requirement and design rule
6. Model representation (physical, analytical, documentation, quantity takeoff)
7. Workflow task / operation
8. Tool, adapter and software environment
9. Result / derived quantity
10. Verification check and evidence record
11. Document / drawing / schedule / issue
12. Approval / decision / exception

## Required graph relationships
- CONTAINS / LOCATED_ON / CONNECTS_TO
- DERIVED_FROM / REPRESENTS / REFERENCES
- PARAMETERIZED_BY / CONSTRAINED_BY / GOVERNED_BY
- CONSUMES / PRODUCES / DEPENDS_ON
- EXECUTED_BY / EXECUTED_WITH
- VERIFIED_BY / SUPPORTED_BY_EVIDENCE
- DOCUMENTS / SCHEDULES / MEASURES
- SUPERSEDES / INVALIDATES / REVALIDATES
- REVIEWED_BY / APPROVED_BY

Relationships should be typed, directional where appropriate, versioned and provenance-bearing. Avoid treating all links as generic untyped edges.

## Minimum object contract
Every persistent object should carry:
- stable internal ID (not relying only on external GUIDs)
- object type and schema version
- project and revision scope
- source/external identifiers where available
- units and coordinate/reference context where applicable
- payload or typed properties
- provenance (source artifact, extraction/import activity, author/agent)
- content fingerprint
- lifecycle/status and timestamps

## Execution contract
A workflow task declares:
- task type and version
- input object IDs and input fingerprints
- parameter-set fingerprint
- ruleset/checklist version
- tool adapter and tool/environment version
- preconditions and required approvals
- outputs and output fingerprints
- execution status, logs, warnings and failure reason

Task statuses must distinguish at least: PLANNED, READY, RUNNING, SUCCEEDED, FAILED, BLOCKED, STALE, REQUIRES_REVIEW, APPROVED. A failed or blocked task must not silently emit trusted outputs.

## Revision and invalidation logic
1. Ingest a new source revision.
2. Match identities using multiple signals; never rely solely on IFC GlobalId.
3. Classify objects as unchanged, modified, added, removed, possible successor/replacement or unresolved.
4. Update the graph with explicit revision lineage.
5. Traverse dependency edges from changed objects.
6. Invalidate only descendants whose declared inputs or governing rules changed.
7. Reuse cached outputs only when all relevant fingerprints, versions and preconditions match.
8. Re-execute affected tasks in dependency order.
9. Re-run required independent checks.
10. Regenerate affected documents and evidence; preserve immutable history.
11. Present an impact report and approval queue to the engineer.

Unknown identity, missing dependencies, unsupported operations or uncertain change propagation must fail closed or require review, not silently assume equivalence.

## Parametric model contract
A parameter definition includes ID, value, unit, type, allowed range/domain, source, owner, constraints, sensitivity/impact metadata and version. Parameter sets are immutable snapshots. A change creates a new parameter-set version and triggers dependency analysis. Separate design variables, fixed inputs, derived parameters and optimisation controls.

## Optimisation contract
- Objectives and constraints are explicit and versioned.
- Candidate generation is separate from engineering acceptance.
- Each candidate records parameter set, solver/tool version, results, constraint violations and reproducibility metadata.
- CAL verifies required outputs independently where practical.
- Optimisation cannot bypass hard constraints, verification gates or engineer approval.

## CAL assurance contract
CAL governs admission of inputs, task preconditions, independent checks, evidence integrity, invalidation, abstention and approval. CAL does not replace specialist solvers or professional engineering responsibility. Verification status must be scoped to the exact model revision, parameters, rules and tool versions assessed.

## Documentation contract
Documents are generated from graph data and controlled templates. Each document/drawing/schedule records its source revision, contributing object IDs, calculation/result references, template version, generation activity and review/approval state. A change to an input must identify affected documents.

## Initial implementation sequence
1. Define typed PEG schema and stable identity/version/fingerprint rules.
2. Implement graph storage and import/export boundary.
3. Implement parameter registry and immutable parameter sets.
4. Implement task/dependency execution with stale-output invalidation.
5. Connect one real IFC import path and one solver/analysis adapter.
6. Add optimisation candidate orchestration.
7. Integrate CAL checks and evidence at task boundaries.
8. Generate one coordinated document/quantity package.
9. Demonstrate a real revision and selective downstream update.

## First vertical-slice acceptance test
Using a permissioned, real or public IFC project fixture:
- import source and record provenance;
- extract selected engineering entities and relationships;
- create a parametric representation with explicit units;
- execute one deterministic engineering workflow;
- record outputs and task fingerprints;
- change one upstream parameter or source object;
- identify affected descendants and preserve unaffected outputs;
- re-execute and reverify affected tasks;
- regenerate affected quantities/documentation;
- produce a traceable change-impact and evidence report.

## Non-goals for v0.1
- Replacing all BIM/CAD/analysis software.
- Building a new general-purpose FEM solver.
- Autonomous professional approval or code-compliance claims.
- Treating AI-generated interpretations as verified engineering facts.
- Full automatic drawing understanding before source-data and review controls exist.

## Engineering productivity measures
Benchmark against the office's existing process using comparable projects:
- engineer-hours per deliverable and per revision;
- elapsed turnaround time;
- manual data transfers and duplicate data entry;
- number of alternatives evaluated;
- rework and detected inconsistencies;
- proportion of outputs with complete traceability;
- false acceptance / false rejection of checks;
- percentage of revision-affected outputs correctly identified.
Do not claim productivity gains until measured.
