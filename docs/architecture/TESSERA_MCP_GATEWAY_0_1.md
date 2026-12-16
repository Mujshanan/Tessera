# Tessera MCP Gateway v0.1

Status: Proposed protocol boundary.

## Purpose
The gateway mediates project-controlled MCP operations. Agents and workflows MUST NOT bypass it for operations whose effects or outputs belong in the project record.

## Registry
For each server, record stable ID/version, transport and endpoint policy (not secrets), host credential reference, provenance/trust classification, discovered tool names and schema digests, allowed capabilities, project policy and last compatibility validation. Server-provided names/descriptions are untrusted metadata, not authorization.

## Admission
Before invocation validate project/agent identity, exact target revision and external document identity, tool existence and pinned schema, arguments and units, permission and policy, preconditions, timeout/idempotency classification, and required human authorization. Unknown or changed schemas require re-admission. Discovery never grants access.

## Execution journal
Before consequential dispatch persist intent with unique execution/attempt IDs, request digest, target revision, tool/schema identity and policy digest. Capture request/response bytes where permitted, with hashes and redaction metadata. Do not rewrite raw responses.

If response is lost after dispatch, use UNKNOWN_OUTCOME and reconcile external state before retry. Do not assume exactly-once semantics unless provided and validated by the server.

## External state
Before and after mutation capture available document identity and state fingerprint. Where supported, export resulting model and create a new Tessera revision. If state cannot be reconciled, mark affected artifacts/results potentially stale and block dependent release.

## Security
Credentials MUST use host-managed secret storage, not project files or prompts. Network destinations, filesystem scope, permissions, output size and duration are policy-controlled. Payload retention must account for confidentiality, privacy and licensing.

A successful MCP response proves only that a response was received, not engineering correctness, safety or code compliance.
