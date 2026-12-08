# Milestone 1 — core integration verification

**Date:** 2026-12-08  
**Branch:** `milestone-1/consolidation-baseline`  
**Deepnote run:** `3c0e57a4-ae62-4904-91ea-08d629a971ed`  
**GitHub Actions:** run `48071048086` (Python 3.12 and 3.13 matrix)

## Fresh test result

Deepnote package install plus pytest: **13 passed**.

GitHub Actions on the same branch also ran the suite on supported Python versions. Python 3.13 completed successfully; the Python 3.12 job was still in progress when this record was first drafted.

## Coverage

- Typed parameter snapshots, deterministic fingerprints and rectangular member geometry.
- Parameter bounds, NaN, missing and unknown parameter rejection.
- PEG typed relationships, descendant invalidation and cycle rejection.
- Workflow cache hits and dependency-aware reruns after an upstream parameter change.
- OpenSeesPy cantilever response against Euler–Bernoulli closed-form values.
- OpenSeesPy truss response against an independent direct-stiffness implementation.
- Zero-area member rejection before solver execution.
- CAL numerical reconciliation and divergent-result rejection.
- Evidence-record checksum validation and tamper detection.
- Hash-linked audit-chain integrity and tamper detection.
- Integrated synthetic workflow: input → OpenSeesPy → direct-stiffness reference → CAL → evidence → report.
- Revision change causes affected tasks to rerun while an unrelated task remains cached.
- Invalid member section causes solver/reference failure and blocks CAL, evidence and report tasks.

## Defect exposed and corrected by the integration test

The first workflow graph omitted the direct input dependency for evidence creation and the CAL dependency for report generation. The evidence task therefore could not read the exact revision input; after that was corrected, the report task lacked its CAL dependency. Both missing edges were added to the test workflow. The final 13-test run passed.

This is a valuable architectural check: a workflow can contain correct individual operations yet still be wrong because its dependency graph is incomplete.

## Scope and non-claims

The integrated example is a synthetic three-member, linear-elastic 2D truss. The direct-stiffness reference is a separate numerical implementation but shares idealised modelling assumptions and some validation logic with the adapter. The CAL functions demonstrate numerical reconciliation and evidence integrity; they do not implement design-code compliance, broad structural validation, cryptographic signing, durable evidence storage or professional certification.
