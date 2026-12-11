# Repository Consolidation Plan

**Status:** Proposed; no implementation or pull-request branches are merged by this document.  
**Baseline:** `main` at `14767bfd4c3b9a501ab68f59a93774c01ef446cd` (reviewed 2026-12-11).

## 1. Purpose

Reduce parallel implementations and establish one tested execution and graph contract before adding another product feature. This is a consolidation change: it defines the integration order, ownership boundaries, and acceptance gates for the existing work. It does not introduce a new runtime, UI, solver, or engineering capability.

## 2. Target architecture

```text
Authoring UI (Dify initially; later Tessera UI)
        |
        v
Canonical, versioned graph contract
        |
        v
Tessera workflow runtime and execution ledger
        |
        +---- engineering adapters (IFC / OpenSeesPy / ETABS boundary)
        |
        v
CAL adapter boundary ----> CAL assurance authority (separate project)
        |
        v
Evidence, approvals, and immutable project revisions
```

Responsibilities:

- **Authoring UI:** graph editing, configuration, inspection, and human review. It is not an engineering calculation authority.
- **Graph contract:** canonical node/port/edge schemas, node identity and version resolution, graph validation, serialization, and semantic fingerprinting. It must be editor-independent.
- **Tessera runtime:** scheduling, dependency execution, retries, caching, provenance capture, and adapter orchestration.
- **Engineering adapters:** translate explicitly supported model subsets to/from solver and authoring systems. Unsupported inputs fail closed with an actionable diagnostic.
- **CAL:** independent assurance/admission and evidence authority. Tessera may dispatch and present CAL decisions; it must not fork or silently reimplement CAL policy.
- **Project storage:** immutable, content-addressed revisions and links between inputs, execution manifests, results, evidence, and approvals.

## 3. Consolidation decisions

### 3.1 One graph implementation

The repository has overlapping graph work in PR #19 (`feature/node-graph-contract-001`) and PR #6 (`feature/embedded-dify-editor`, including `packages/tessera-graph`). Do not merge both as independent graph systems.

Adopt one editor-independent graph contract. Reconcile the strongest parts of both branches:

- Preserve typed ports, explicit node identity/version, semantic domains, external input contracts, provenance, and authorization boundaries where already implemented and testable.
- Preserve the tested integration with Tessera's existing workflow/engineering runtime.
- Keep Dify-specific import/export and editor integration in an adapter package; Dify is an authoring surface, not a second authoritative execution engine.
- Define one canonical serializer and one graph fingerprint implementation. Layout coordinates, viewport state, and editor-only metadata must not affect engineering graph identity.
- Resolve the package location and public API before migrating callers. Remove or deprecate duplicate implementations only after compatibility tests demonstrate parity.

**Required invariant:** changing an unused registry entry or editor layout must not change a graph's semantic fingerprint; changing an executable node version, configuration, port binding, or dependency must change it.

### 3.2 Integrate IFC/CAL only after graph convergence

PR #24 (`integration/tessera-cal-001`) is the candidate source for the restricted IFC Structural IR and CAL-governed execution path. It is downstream of the graph convergence milestone: first establish the canonical graph and runtime API, then review and integrate PR #24's capabilities in coherent, independently testable units. Do not merge its full history blindly.

The accepted scope must remain explicit: IFC4 inventory and a restricted planar-truss translation path with supported member, point-support, and global nodal-load interpretations. This is not general IFC-to-FEM.

Reconcile PR #22 (assurance context) and PR #23 (run binding) against the canonical execution manifest and CAL adapter. Avoid parallel assurance-context or dispatch-binding contracts.

### 3.3 Keep approval separate from execution

PR #25 (detached engineering approval) is downstream of stable evidence identity. Approval records must bind to immutable evidence and model/revision hashes. Do not describe the current prototype as a complete trusted-key, signature-revocation, or production identity service unless those components are implemented and tested.

### 3.4 Keep CAL separate

Tessera owns orchestration and integration. CAL owns its assurance decisions and evidence rules. Keep the CAL interface versioned and explicit. Before distributing or deploying CAL-derived code, resolve the MovingSpace/CAL licensing and permitted-use decision; until then, treat the integration as controlled internal development.

## 4. Integration order

| Order | Existing work | Action | Exit condition |
|---|---|---|---|
| 0 | `main` | Freeze baseline and record exact commit; keep CI green | Baseline tests pass on exact SHA |
| 1 | PR #19 + PR #6 | Converge the editor-independent graph contract and the tested WorkflowEngine-backed runtime; keep editor-specific behavior in adapters | One canonical graph model, serializer, validator, fingerprint, and runtime |
| 2 | PR #24 | Reconcile restricted IFC Structural IR and CAL dispatch against the canonical graph and run contracts | Restricted IFC-to-truss vertical slice passes independently through the canonical runtime |
| 3 | PR #22 + PR #23 | Bind assurance context and run dispatch to the canonical execution manifest | Evidence and CAL invocation refer to the same immutable run identity |
| 4 | PR #25 | Integrate detached approval after evidence identity is stable | Approval binds to exact model, run, evidence, and policy versions |
| 5 | PR #6 Dify work | Validate Docker-based editor workflow and adapter round-trip | Create, connect, configure, save, reopen, import/export, then execute through Tessera |
| 6 | UI work | Begin product UI only after graph contract and backend execution boundaries are stable | UI is a client of the same contract/runtime; no duplicate engineering engine |

Do not close or delete source PRs/branches until their unique changes have been mapped to an accepted commit or explicitly marked obsolete.

## 5. Correctness work required during consolidation

These are blockers to claiming deterministic, reproducible graph execution. Implement them with regression tests in the relevant code-focused follow-up commits; this plan itself does not pretend to fix them.

### Graph snapshot and fingerprint

- Deep-copy or deeply freeze node configuration and input bindings at compile time.
- Compile and execute against the exact same immutable snapshot.
- Recompilation is required after any semantic graph change.
- Exclude unused registry entries and editor layout from semantic graph identity.
- Include node type/version, normalized configuration, typed input/output bindings, and executable dependency edges.

### Parameter and unit semantics

- Normalize physical quantities to canonical SI values at the contract boundary, retaining declared/display units as metadata.
- Make dimensionality explicit on parameter values and graph ports.
- Reject dimensionally invalid connections and conversions.
- Verify equivalent representations (for example, 300 mm and 0.3 m) produce equivalent canonical fingerprints.

### Parameter dependency graph

- Represent multiple typed relationships between the same entities without overwriting one another.
- Distinguish computational dependencies from references, evidence links, and approval relationships.
- Invalidate only descendants reached through computational dependency edges.
- Add tests for parallel edge types and non-computational relationships.

### Execution reproducibility and cache

- Replace permissive `default=str` hashing with a documented canonical serializer that rejects unsupported values.
- Bind cache identity to operation identifier/version, implementation digest, normalized input fingerprints, environment/dependency fingerprint, and relevant configuration.
- Record the manifest and resulting evidence against the same run identity.
- Test invalidation, failed runs, retries, process restart, and cache reuse across equivalent inputs.

### Structural validation boundary

- Keep the current planar linear-elastic truss capability explicitly scoped.
- Distinguish model integrity checks, numerical solvability/stability checks, independent numerical comparison, code checks, and CAL admission.
- Do not imply general FEM, nonlinear, buckling, connection, or comprehensive code-check capability from the current prototype.
- Keep candidate optimization separate from acceptance and verification.

## 6. Acceptance gates

A consolidation milestone is accepted only when all applicable gates pass on the exact PR head SHA.

### Contract and runtime

- [ ] There is exactly one canonical graph schema, validator, serializer, and semantic fingerprint implementation.
- [ ] Graph configuration is immutable or snapshot-isolated after compilation.
- [ ] Layout-only changes do not change the semantic graph fingerprint.
- [ ] Executable graph changes do change the fingerprint.
- [ ] Typed ports reject incompatible units and semantic domains.
- [ ] Only computational dependency edges trigger downstream invalidation.
- [ ] Cache reuse requires matching implementation and environment identities.
- [ ] Failed and interrupted runs cannot be mistaken for successful cached runs.

### IFC / solver vertical slice

- [ ] A documented supported IFC fixture translates to the restricted Structural IR.
- [ ] Unsupported IFC constructs fail closed and identify the unsupported interpretation.
- [ ] The translated model is solved by the declared OpenSeesPy adapter.
- [ ] An independent reference calculation is run and compared under documented tolerances.
- [ ] Numerical comparison is distinct from code compliance and CAL admission.
- [ ] The run manifest, model revision, solver identity, and results are linked.

### CAL and approvals

- [ ] Tessera invokes CAL through a versioned adapter contract.
- [ ] CAL's decision is preserved as CAL output; Tessera does not synthesize a substitute PASS.
- [ ] Evidence hashes and provenance bind to the exact run and model revision.
- [ ] Human approval is detached from execution and binds to immutable evidence.
- [ ] Licensing and deployment constraints are documented before external distribution.

### Dify acceptance

- [ ] Docker environment starts from documented instructions.
- [ ] User can create a graph, add nodes, connect ports, and configure values.
- [ ] Graph can be saved, stopped, reopened, and recovered without semantic drift.
- [ ] Import/export round-trip preserves the canonical graph contract.
- [ ] Dify does not execute structural calculations independently of Tessera.
- [ ] Execution results and CAL evidence return to the same project/run record.

### Engineering claims

- [ ] Tests and docs state the actual supported model subset.
- [ ] A passing solver comparison is not labelled as code compliance.
- [ ] No general IFC-to-FEM or production ETABS integration claim is made without corresponding acceptance evidence.

## 7. Pull-request hygiene

- Keep this consolidation PR documentation-only.
- Subsequent implementation PRs should each address one bounded correctness or integration concern and name the prerequisite contract version.
- Require exact-head CI and report the tested commit SHA and test count.
- Every PR description must state: scope, out-of-scope items, dependencies, compatibility impact, tests, and rollback strategy.
- Avoid merging long-running integration branches wholesale; cherry-pick or split coherent changes where practical.
- Once unique changes are reconciled, close superseded PRs with links to the accepted replacement work and archive obsolete branches.

## 8. Explicit non-goals

This consolidation does not add a React application, Three.js viewer, new node catalog, LangGraph orchestration, new solver formulation, general IFC importer, general FEM, optimization product, or production identity provider. Those are deferred until the contract, reproducibility, and restricted engineering vertical slice meet the acceptance gates.

## 9. Definition of done

The consolidation is complete when the repository has one graph contract and runtime path, one Tessera-to-CAL boundary, a reproducible execution manifest/cache contract, a tested restricted IFC-to-solver-to-CAL evidence path, and a validated authoring adapter. Only then should the next PR introduce a new product feature.
