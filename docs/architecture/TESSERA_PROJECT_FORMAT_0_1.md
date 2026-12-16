# Tessera Project Format v0.1

Status: Proposed portable format. MUST, MUST NOT, SHOULD and MAY are normative terms.

## Layout
- tessera.yaml
- README.md
- project/metadata.yaml and requirements.yaml
- artifacts/sha256/<prefix>/<digest>
- revisions/index.json
- workflows/
- skills/
- integrations/mcp/servers.yaml
- executions/index.json
- evidence/records/, raw/, certificates/, approvals/
- reports/
- .tessera/cache/ and runtime/

The .tessera directory is disposable runtime state and MUST NOT be required to interpret the portable project. Native application files may be content-addressed artifacts or use explicitly declared external providers.

## Manifest
The root manifest MUST declare format name/version, stable project UUID, display name, disciplines, minimum Tessera version, schema/profile identifiers, registry paths, required CAL interface version if applicable, policy references and plugin lockfile reference. Credentials and private tokens MUST NOT be stored there.

## Identity
Logical IDs identify entities; hashes identify exact content; version strings express compatibility; signatures authenticate a signer under a trust policy. These concepts MUST NOT be conflated.

Use SHA-256 with domain-separated preimages, e.g. TESSERA:REVISION:V1 followed by a zero byte and canonical bytes. Exclude the hash field from its own preimage. Record algorithm and domain tag.

Structured JSON MUST reject duplicate keys, NaN and infinities. Use a documented canonicalization profile; RFC 8785 JCS is proposed. Native engineering files MUST be hashed as exact bytes. Do not infer semantic equivalence from filenames or visual appearance.

## Revisions
An immutable revision references parent revisions, artifact hashes, engineering inputs and units, computational configuration, solver/application identities, relevant MCP tool schema identities, policy/workflow hashes and provenance.

Restore MUST create a new revision, never rewrite history. External edits not reconciled into an identified state mark affected results potentially stale.

## Persistence profiles
The portable format does not prescribe one runtime database. A project MAY use file-only registries or a transactional local index such as SQLite. If an index is used, document whether it is authoritative or rebuildable, enforce consistency with exported records, and define recovery/backup. This accommodates the current Tessera SQLite/version-control prototype.

## Artifact paths
References MUST be project-relative or use an explicitly declared provider URI. Reject path traversal outside the project root unless authorized. Symlink handling must be explicit. Missing artifacts or hash mismatches block dependent execution and release.

## Dependencies
Derived artifacts MUST declare dependencies by stable ID and content hash. Changed dependencies invalidate descendants unless a documented scope-aware rule proves irrelevance. Conservative default: stale/withdrawn.

## Portability
A project export MUST permit validation of identity, schema compatibility, artifact integrity and evidence references without a live MCP server. Re-execution may require external software.
