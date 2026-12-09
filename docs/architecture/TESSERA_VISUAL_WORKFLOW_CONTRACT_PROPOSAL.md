# Tessera Visual Workflow Contract — Proposal v0.1

**Status:** Proposed for review; partially prototyped in `packages/tessera-graph`; not frozen or production-ready  
**Scope:** Boundary contract between a visual workflow editor (initially Dify) and Tessera's authoritative project, execution, CAL and evidence services.

This proposal deliberately separates graph authoring from engineering execution. It is a starting contract for review, not a claim that Dify already emits this schema or that an adapter exists.

## 1. Authority and trust boundary

The editor is an untrusted authoring client. It may propose a graph and node configuration. It does not grant engineering execution authority.

Tessera is authoritative for:
- project and model identity, revisions and approvals;
- canonical node definitions, schemas and compatibility;
- graph validation and compilation;
- execution scheduling and deterministic engineering execution;
- CAL admission, verification, abstention and evidence;
- immutable links among input snapshots, executions, outputs, human decisions and evidence.

Dify workflow IDs, run IDs and JSON are external references and imported payloads, not Tessera project identities or proof of engineering validity.

**Required rule:** No editor action, imported node, plugin, LLM output or human override may directly invoke a solver or bypass Tessera's validation, execution policy or CAL.

## 2. Canonical graph envelope

The adapter submits a normalized graph envelope. The envelope is versioned independently from Dify's own workflow format.

| Field | Requirement | Meaning |
|---|---|---|
| `contract_version` | Required | Version of this Tessera graph contract, initially `0.1`. |
| `graph_id` | Required | Stable Tessera graph identity; never inferred from a Dify ID alone. |
| `graph_revision` | Required | Immutable revision identifier or monotonic revision number. |
| `project_id` | Required | Tessera project identity. |
| `source` | Required | Editor name, editor workflow ID, editor revision and import timestamp. |
| `nodes` | Required | Node instances with stable IDs, canonical type/version and configuration. |
| `edges` | Required | Directed, typed connections between named ports. |
| `declared_inputs` | Required | External inputs with units, types and provenance requirements. |
| `declared_outputs` | Required | Requested outputs with types, units and acceptance requirements. |
| `metadata` | Optional | Display layout and non-authoritative UI metadata. |

Layout coordinates, colours, labels and editor-specific metadata must not affect graph meaning or deterministic graph hashes.

## 3. Canonical node manifest

Each executable node type is registered in Tessera, not invented by the editor. A manifest contains:

- `type_id`: namespaced immutable identifier, e.g. `tessera.structural.model.import_ifc`;
- `version`: semantic version of the node contract;
- `display_name` and `description`;
- `category`: import, transform, analysis, verification, optimization, reporting, integration, human-review or utility;
- `lifecycle_status`: `active`, `deprecated` or `disabled`;
- `replacement_type_id` and `replacement_version`: optional exact replacement pair; both must be present or both absent;
- `sunset_at`: required ISO date for deprecated manifests and forbidden for other lifecycle states;
- `config_schema`: versioned schema for node configuration;
- `inputs[]` and `outputs[]`: named typed ports;
- `execution_class`: pure, external-read, solver, optimization, verification or human-review;
- `determinism_policy`: deterministic, conditionally deterministic or non-deterministic;
- `required_capabilities[]`: permissions and runtime capabilities;
- `cal_policy`: applicable admission and verification requirements;
- `implementation_ref`: Tessera-owned implementation and version;
- `deprecation`: optional replacement and sunset policy.

An editor-provided node type is not executable merely because it appears in an imported graph. It must resolve to an enabled Tessera manifest with a compatible version.

**Lifecycle and version policy:** `type_id@version` is an exact identity. Registry resolution never performs semantic-version range matching, implicit upgrades, or automatic replacement. Active manifests are eligible for future compilation; deprecated manifests remain resolvable for inspection/migration and produce a non-blocking graph-validation warning with their sunset date and optional exact replacement; disabled manifests produce a blocking graph-validation diagnostic. The registry's execution-resolution method returns active manifests only. A compiler must use that active-only lookup and independently re-check policy at compile/admission time; a warning from graph inspection is not execution authorization. Replacement requires an explicit graph revision and revalidation against the replacement manifest.

## 4. Port and edge semantics

Every port has:
- stable `name`;
- `data_type` and `schema_version`;
- `unit` where dimensional;
- `cardinality` (one, optional-one or many);
- `required` flag;
- optional semantic `domain` identifier;
- output-side `provenance_guarantees[]` and `domain_guarantees[]`;
- input-side `provenance_requirements[]` and `domain_requirements[]`.

Each externally supplied input also carries an `external_input_contracts[]` entry keyed by node and port. It identifies a non-empty `source_ref`, the supplied semantic domain, and claimed provenance/domain guarantees. The graph validator requires exactly one contract for every declared external input and checks those claims against the receiving port's requirements. A source reference and declared guarantee are assertions, not evidence: runtime ingestion must resolve and hash the artifact, and CAL/evidence controls must establish actual lineage and validity.

A connection must preserve every declared target requirement: the source output's guarantee sets must contain the target input's requirement sets. If the target names a semantic domain, the source domain must match exactly. These are manifest-level compatibility checks, not payload inspection or proof that a producer's claims are true. Runtime evidence and CAL must establish actual lineage and validation outcomes.

Every edge identifies `from.node_id`, `from.port`, `to.node_id`, and `to.port`. An edge is valid only if both ports exist, types and schema versions are compatible, units are convertible under an explicit unit policy, cardinalities are respected, and required inputs are satisfied.

No implicit unit conversion, lossy coercion, hidden default, or schema upgrade may occur during execution. Any permitted conversion must be represented as an explicit, versioned transform with recorded provenance.

## 5. Graph validation and compilation

Import is a staged process:

1. **Parse:** validate envelope syntax and supported contract version.
2. **Resolve:** map every node to an enabled canonical manifest and exact version.
3. **Validate:** check configuration schemas, ports, edge typing, units, cardinality, required inputs, cycles and capability requirements.
4. **Authorize:** verify project permissions, revision state, approval requirements and CAL policy.
5. **Compile:** produce an immutable Tessera execution plan from the validated graph revision.
6. **Admit:** CAL evaluates the execution request and may admit or reject/abstain.
7. **Execute:** only Tessera's controlled runtime invokes engineering implementations.
8. **Verify and record:** CAL and evidence services record results, checks, limitations and provenance.

A failed stage blocks all later stages. There is no silent fallback to editor-side execution. Cycles are rejected by default; future iterative constructs require explicit bounded loop semantics, termination policy and CAL review.

### 5.1 Implemented execution-boundary prototype

The `packages/tessera-graph` prototype now contains a first, deliberately narrow authorization and compilation boundary:

- `AuthorizationGrant` binds a grant identifier, issuer, subject, project, graph ID, exact graph revision, permissions, capabilities, approval state and authorization-policy version.
- `authorize_graph` checks project/revision scope, the `workflow.execute` permission, approval state, active exact-version manifests and the union of node-required capabilities.
- `compile_execution_plan` refuses graph errors or authorization failures, then produces a deterministic topological order, exact node-manifest SHA-256 fingerprints, implementation references, execution/determinism classes, node CAL policies, required capabilities and a plan digest.
- The graph digest excludes non-authoritative editor metadata/layout while retaining graph structure, configuration, source provenance and declared external-input contracts.
- `create_execution_request` binds the compiled plan to a model revision, requested outputs, CAL policy version and content-addressed snapshots for every declared external input. It rejects missing/duplicate snapshots, mismatched source references, malformed SHA-256 values and graph/authorization-subject substitution.

**Trust limitation:** these are pure Python contract checks, not an identity provider or authorization server. They do not authenticate the issuer, verify grant signatures, check revocation/expiry, resolve source references, prove that a supplied digest matches artifact bytes, or enforce policy at a runtime boundary. A trusted service must issue and cryptographically verify grants, resolve and hash the actual artifacts, re-check authorization immediately before execution, and pass the request through CAL admission. No solver is invoked by this package. There is not yet an execution-result/evidence store or CAL adapter.

The prototype is not a frozen production API. Its role is to make the trust boundary explicit and testable before implementing a scheduler or connecting engineering solvers.

A first immutable `ExecutionResult` contract is also implemented. It binds the execution and plan IDs to the originating request hash, project/graph/model revisions, runtime and solver versions, per-node terminal statuses, output artifact references and hashes, and a versioned CAL disposition with decision/evidence references. The builder checks node-record coverage, status consistency, requested-output presence for successful runs, output hash shape and CAL admission when any node requires CAL. It creates a canonical result digest. This validates record consistency only; it does not verify runtime signatures, artifact bytes, timestamps, CAL evidence authenticity or persist an append-only audit record.

## 6. Execution request and result separation

The compiled execution request references:
- project and model revision;
- graph ID and graph revision;
- canonical node manifest versions;
- immutable input snapshot hashes;
- requested outputs and acceptance criteria;
- runtime and solver versions;
- user/agent identity and authorization context;
- required CAL policy version.

The execution result references the request hash and records:
- execution ID and state;
- per-node status and timestamps;
- output references and content hashes;
- solver/runtime identity and relevant settings;
- warnings, errors and abstentions;
- CAL decision and verification evidence;
- human review/approval events where required.

A successful editor-side workflow run is not a successful Tessera engineering execution. Only a Tessera execution record with the required CAL disposition may be represented as accepted engineering output.

## 7. Revision, override and audit requirements

Graph revisions are immutable. Editing a graph creates a new revision; it must not rewrite a prior execution's inputs.

Human overrides are first-class, append-only events. At minimum record:
- event ID and event type;
- actor identity and role;
- timestamp;
- target project, graph/model revision and execution;
- prior value/hash and accepted replacement value/hash;
- reason and scope;
- affected nodes, outputs and downstream evidence;
- approval state and approving actor where applicable.

An override never edits or erases prior evidence and never converts a rejected or abstained CAL result into a certified result. A new execution/review is required after a material change.

## 8. Dify adapter rules

The Dify adapter is a translator, not an authority:
- preserve the original Dify workflow export and its content hash as source evidence;
- map only explicitly allow-listed Dify node types to canonical Tessera manifests;
- reject unknown, unsupported, ambiguous or semantically lossy node mappings;
- preserve source node IDs as external references, while assigning Tessera node instance IDs;
- translate only declared parameters; do not infer structural engineering values from prompts;
- keep LLM/agent-generated content untrusted until schema-validated and, where relevant, human-reviewed;
- emit a normalized graph envelope and validation report;
- never execute the imported Dify workflow as a substitute for Tessera's compiled plan.

## 9. LFX interoperability

LFX/Langflow compatibility is a separate optional importer/exporter. It must target the same canonical Tessera graph envelope and validation pipeline. It is not a Dify runtime dependency and must not be treated as a Dify executor.

## 10. Initial structural workflow acceptance target

After the Dify baseline is runtime-accepted and this contract is reviewed, the first engineering demonstration should be deliberately narrow:

1. import a controlled structural model or IFC fixture;
2. validate project/model identity and source provenance;
3. create a canonical analysis request;
4. invoke one approved structural solver through Tessera;
5. run CAL checks and record pass/reject/abstain outcomes;
6. publish quantities and a report linked to the exact model and execution revisions.

No design-code compliance, physical safety, mesh convergence or real-world fitness claim follows merely from successful graph execution.

## 11. Decisions still requiring review

Before declaring this contract frozen, review:
- identifier format and revision strategy;
- JSON Schema/typed schema technology and compatibility policy;
- exact unit system and conversion registry;
- graph cycle and conditional-branch semantics;
- project permissions and approval matrix;
- CAL policy binding and required evidence schema;
- editor import/export fidelity and supported Dify node allow-list;
- retention, signing and hash algorithm policy.

**Current status:** Proposal only. No production schema, adapter, node registry or Dify runtime integration is claimed by this document.
