# CAL structural integration 0.1

## Status

Implemented on `feature/cal-governed-structural-workflow`. This is an internal integration prototype and not a production deployment or engineering certification.

## Responsibility boundary

- Tessera owns the project revision, structural task graph, solver/reference adapters, quantities, revision propagation and review report.
- OpenSeesPy performs the declared 2D truss analysis.
- Tessera's direct-stiffness implementation computes the comparison result independently of the OpenSeesPy solver implementation.
- The MovingSpace CAL kernel governs the reconciliation task: version-bound task contract, explicit service-principal authorization, artifact/runtime measurement, verifier invocation, append-only evidence ledger and run-closure verification.
- Engineers retain professional review and approval authority.

CAL is not the structural solver. The current verifier checks numerical agreement between two implementations sharing the same idealized model assumptions. It is not independent physical validation and is not a design-code check.

## Run sequence

1. Tessera resolves the selected immutable project revision and computes the model, solver result, direct-stiffness reference and quantity takeoff.
2. The adapter normalizes result identifiers into CAL's JSON contract without changing numeric values.
3. A CAL `VersionManifest` binds contract, task, model fingerprint, Tessera software version, policy file digest and verifier file digest.
4. `ArtifactAttestation` measures the actual solver adapter, verifier, policy and integration-configuration files.
5. A host-supplied `AuthorizationService` and explicit service-principal grant authorize the exact task operation, input hash and manifest hash for the `execute` scope. Missing grants are recorded as authorization denials and cause CAL `ABSTAIN`.
6. `CALEngine` executes the registered reconciliation operation and calls a separate verifier. The verifier returns `PASS`, `FAIL` or `ABSTAIN`.
7. CAL persists authorization, artifact attestation, runtime measurement, run start, execution, verification, RunRecord and run completion in its SQLite EvidenceLedger.
8. Tessera checks both ledger integrity and the exact CAL run closure. Only `PASS` plus valid evidence closure can proceed to Tessera's revision-bound evidence and review report.
9. The report remains `READY_FOR_ENGINEER_REVIEW` and `AWAITING_ENGINEER`; no automated professional approval occurs.

A CAL invocation is run-specific and is not reused from Tessera's numerical task cache. Solver/reference outputs may still be reused when their exact dependency fingerprints match.

## Installation and pin

The optional `cal` extra pins the MovingSpace package to commit
`466d234358b5191636ee3a7625cbd2ec0891e88b`. This is a reproducible source pin,
not a release from a merged CAL main branch. This revision is the CAL 0.10.0 implementation that contains the `cal.external_assurance` sidecar API used by this adapter; the later 0.19.0 revision does not contain that module. CAL's package metadata currently
marks its licence decision as pending. Do not distribute this dependency or
claim a settled licensing position until that is resolved.

## Evidence and trust limits

- The CAL ledger is separate from the Tessera project/version database.
- The service-principal grant is supplied by the host and does not authenticate a human.
- CAL's runtime measurement is an in-process measurement, not a hardware root of trust.
- SQLite hash-chain evidence is tamper-evident, not WORM storage.
- The integration does not provide distributed consensus, secure key custody, remote anchoring, backup automation or production multi-user authorization.
- Solver/reference agreement does not prove physical fidelity, structural safety or code compliance.
- Quantity output remains gross member volume/mass and excludes connections, gussets, welds, bolts, fabrication allowances and secondary steel.

## Tests

The integration tests cover:
- successful OpenSeesPy/reference reconciliation with CAL `PASS`;
- persisted authorization, artifact/runtime attestation and valid CAL run closure;
- a second identical Tessera run creating a fresh CAL closure rather than reusing the prior governance event;
- deliberate solver-output corruption producing CAL `FAIL` and blocking Tessera evidence/report creation;
- malformed result identity producing CAL `ABSTAIN`.

CI installs the optional CAL extra and runs the integration suite on the supported Python matrix. Deepnote exact-commit reproduction remains a separate evidence gate.
