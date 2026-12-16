# Tessera–CAL Interface v0.1

Status: Proposed adapter contract. Compatibility must be checked against the exact CAL revision and package pin.

## Responsibility
Tessera owns project/revision identity, workflows, solver/reference execution, MCP provenance and reports. CAL independently evaluates declared admission, authorization, verification and evidence closure. Engineers retain professional review and approval.

Tessera MUST NOT synthesize, upgrade, reinterpret or overwrite a CAL verdict.

## Adapter requirements
The adapter MUST declare exact CAL interface/implementation version; validate schemas; bind requests to project, revision, execution, contract, policy and evidence digests; preserve original CAL response/certificate bytes; validate authenticity and closure using the supported CAL API; reject mismatched scope, stale inputs, unknown verdicts and malformed certificates; and fail closed when CAL is unavailable or unverifiable.

Tessera-side ABSTAIN caused by transport/adapter failure MUST be distinguishable from a CAL-issued ABSTAIN.

## Request envelope
A stable envelope should contain interface version, unique request ID, project ID, exact revision hash, execution ID/hash, contract ID/version/hash, policy hash, input/result/reference artifact hashes, provenance/verifier identities and required closure profile.

## Response envelope
Expose request ID, CAL implementation/interface identity, original verdict (PASS/FAIL/ABSTAIN), contract/scope identity, certificate ID/hash, evidence root/closure reference, validation result and adapter-level abstention reason.

Exact field names and serialization MUST come from the selected CAL API, not this conceptual envelope.

## Release
CAL PASS advances only to the next authorized stage. Engineer release requires a separate authenticated approval bound to exact revision, certificate and scope. FAIL and ABSTAIN block release. PASS does not establish general physical validity, safety or code compliance.

## Current compatibility warning
Tessera currently documents a prototype adapter using legacy cal.external_assurance pinned to a specific MovingSpace commit. Its integration document says later CAL 0.19.0 does not contain that module. CAL main describes a separate extracted package. This contract is an adapter boundary, not a claim that the existing adapter works with current CAL main. A separate compatibility task must compare exact APIs, licensing and tests before changing pin or implementation.

The adapter MUST validate the exact run closure and ledger integrity required by the selected CAL version. Numeric PASS without valid evidence closure is not accepted.
