# Liberation Stack — vertical slice 0.1

**Status:** implementation acceptance increment; draft pull request  
**Product thesis:** Liberation From Repetitive Chains  
**Scope:** one versioned 2D truss workflow, from canonical input change to engineer-reviewable output.

## Product contract

Tessera removes repetitive workflow plumbing without replacing engineering mechanics or professional responsibility.

- **Tessera** owns the canonical project/revision record, dependency graph, workflow execution, specialist adapters and deliverable assembly.
- **CAL** owns the declared assurance contract: admission where configured, independent result reconciliation, evidence validation, fail-closed dispositions and audit linkage. CAL does not become the structural solver or code authority.
- **Reference computation** is performed by deterministic engineering implementations. The current vertical slice uses OpenSeesPy and a separate direct-stiffness implementation under the same idealised linear-truss assumptions.
- **The engineer** reviews the evidence and retains approval authority. A successful computation or CAL reconciliation is not code compliance or professional approval.

## Existing implementation reused

This increment deliberately reuses the M1–M3 foundations on `main`:

| Existing module | Responsibility |
|---|---|
| `tessera_core.versioning` | Immutable snapshots, revision history, branch-head concurrency and semantic diffs |
| `tessera_core.workflow` | Dependency-aware execution, cache reuse and task invalidation |
| `tessera_core.production` | Versioned truss production workflow |
| `tessera_adapters.opensees_truss` | OpenSeesPy analysis and direct-stiffness reference implementation |
| `tessera_core.assurance` | Numerical reconciliation, evidence integrity and hash-linked audit primitives |
| Optional CAL sidecar adapter | Process-isolated CAL admission and verification when explicitly configured |

The draft design-basis contract in PR #15 remains a separate project-level contract proposal. It must be reviewed and integrated without silently selecting codes, editions, load factors, risk categories or serviceability limits. The existing production fixture does not claim to implement those code provisions.

## End-to-end acceptance path

1. Create a canonical project snapshot with explicit structural and load-case objects.
2. Commit the snapshot as an immutable project revision.
3. Execute the workflow against that exact revision.
4. Generate the analytical model from the structural input.
5. Admit the external computation through the configured CAL boundary where enabled.
6. Run OpenSeesPy and the independent direct-stiffness reference.
7. Reconcile displacements, reactions and member axial forces against declared numerical tolerances.
8. Calculate the declared gross member quantities.
9. Create revision-bound evidence and link it to the execution record.
10. Produce a review report with explicit computation, verification, evidence and approval states.
11. Change one canonical input, commit a new revision, inspect the semantic diff and rerun only affected workflow tasks.
12. Confirm the new report is bound to the new revision and still awaits engineer approval.

## Status semantics

Do not collapse these states into one generic PASS:

- **Computation:** solver execution succeeded or failed.
- **Numerical verification:** independent reconciliation passed or failed within declared tolerances.
- **Evidence:** the record is internally intact and bound to its declared revision/run context.
- **Engineering design checks:** separate provision-specific checks with their own applicability, demand, capacity, method and evidence. Not supplied by this fixture.
- **Approval:** remains `AWAITING_ENGINEER` until an authorised engineer reviews and approves.

A numerical tolerance is not a structural capacity. Numerical reconciliation passing does not imply structural utilization is acceptable. A structurally acceptable result does not imply that all code provisions, stability modes, connections or serviceability criteria have been checked.

## Acceptance test added in this increment

`tests/test_liberation_stack_acceptance.py` exercises the existing production workflow:

- Initial revision executes successfully and produces a valid review report.
- The test changes one member section area by 20 percent.
- The project store records a new immutable revision and reports only the structural object as modified.
- The workflow reruns the model, solver, reference, quantities, reconciliation, evidence and report tasks.
- The second report is bound to the new revision and remains pending engineer approval.
- Revision history retains both immutable revisions.

This test is an integration acceptance test over the synthetic three-member truss fixture. It is not a validation study for real structures.

## Explicit limits

The current vertical slice is restricted to a small, idealised, linear-elastic, pin-jointed 2D truss. It does not establish:

- code compliance or jurisdictional applicability;
- member buckling, local/global stability, second-order effects or imperfections;
- connection, gusset, weld or bolt resistance;
- nonlinear material or geometric response;
- load generation or code-prescribed load combinations;
- IFC interoperability, drawing production or construction release;
- production-grade multi-user persistence, distributed execution or sandbox isolation;
- external timestamping, digital signatures or immutable/WORM evidence storage.

The SHA-256 evidence digest detects changes to the declared record; it is not a digital signature or an immutable external anchor.

## Exit gate for this increment

- [ ] New acceptance test passes in the repository CI matrix.
- [ ] Existing test suite remains green.
- [ ] The new revision changes the canonical fingerprint.
- [ ] Only dependent workflow stages are recomputed.
- [ ] Evidence and report bind to the revised project revision.
- [ ] No result is represented as professional approval or code compliance.

## Next implementation after acceptance

Integrate the reviewed design-basis contract with the canonical project snapshot and task dependency graph. Then add provision-specific checks only when their governing standard, edition, applicability, inputs and independent verification are explicit. Keep screening/ML and FFD downstream of this deterministic baseline.
