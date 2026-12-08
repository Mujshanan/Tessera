# Tessera Structural Workflow v0.3 — Verification Record

## Status
Executed successfully in Deepnote on 2026-12-08. This is an integrated prototype run, not a production deployment.

## Executed dependency chain
INPUT -> {OPENSEES, REFERENCE} -> CAL -> EVIDENCE -> REPORT

An unrelated BEAM schedule branch was included to test selective cache reuse.

## Real engineering computation
- OPENSEES task: imported saved module src/tessera_adapters/opensees_truss.py and executed the OpenSeesPy 2D truss.
- REFERENCE task: independently assembled and solved the 2D truss direct-stiffness system using NumPy.
- CAL task: compared nodal displacements, support reactions and member axial forces using configured tolerances.
- EVIDENCE task: generated a SHA-256 digest over the CAL verification record.
- REPORT task: emitted READY_FOR_ENGINEER_REVIEW, explicitly not engineer-approved or issued.

## Execution evidence
- First run: all seven tasks succeeded.
- Identical second run: all outputs reused from cache; handler counts unchanged.
- Changed load from 100 kN to 125 kN: INPUT and all dependent analysis, reference, CAL, evidence and report tasks reran.
- Unrelated BEAM branch remained cached.
- Handler counts after three runs: input=2, OpenSees=2, reference=2, CAL=2, evidence=2, report=2, beam=1.
- Invalid zero-area member: both solver and reference tasks failed; CAL, evidence and report were blocked. No report was issued.
- Evidence digest for latest valid run: 3b5c2839801e879954a4692233c4d143cbe4897bc57493a2c68e03fd18ebdb5.

## Scope and limitations
- Synthetic linear-elastic 2D pin-jointed truss only.
- Solver and reference implementations are distinct numerical implementations but execute in the same notebook process; this is not process-isolated or security-isolated verification.
- Workflow engine SQLite ledger in this prototype uses in-memory storage. Durable multi-process storage, concurrency, crash recovery and access controls remain untested.
- Evidence digest detects changes relative to the recorded payload but is not a digital signature or tamper-proof external archive.
- No ETABS exchange, IFC, nonlinear analysis, design-code verification, physical validation or professional approval was performed.
- Report state means computational checks passed and package is ready for engineer review only.

## Next engineering milestone
Package the structural workflow handler behind a stable adapter interface, then add a 2D portal-frame benchmark. After that, integrate ETABS API execution and test cross-platform model and result reconciliation.
