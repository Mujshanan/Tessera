# Project lifecycle records and API — 0.1

## Purpose

This increment adds the first versioned project-lifecycle records and HTTP
transport to Tessera. It builds on the existing `EngineeringObject` identity
contracts and `ProjectVersionStore`; it does not introduce another database,
graph runtime, or CAL implementation.

## Persistence model

The existing SQLite `ProjectVersionStore` remains the canonical persistence
boundary for this increment. A project snapshot contains:

- `schema`: `TESSERA-PROJECT-1.0`
- `project`: immutable project metadata
- `objects`: immutable records keyed by stable record ID

Adding a record commits a new immutable project revision using optimistic
concurrency against the branch head. The previous snapshot remains readable.
Duplicate record IDs are rejected. Relationships are checked before commit.

This is an initial snapshot-backed persistence implementation, not a normalized
multi-user relational schema. A future migration may normalize high-volume
collections while preserving the same record IDs, revision semantics, and API
contracts.

## Initial records

- ProjectRecord
- StructuralElementRecord
- DocumentRevisionRecord
- CalculationRevisionRecord
- InspectionRecord
- SiteObservationRecord
- RFIRecord
- NCRRecord
- EngineeringDecisionRecord
- ChangeRecord
- EvidenceRecord
- RecordDependencyRecord

The existing `EngineeringObject`, `Representation`, `RepresentationLink`,
and `PropertyRecord` contracts remain the canonical cross-application
engineering identity/provenance layer. StructuralElementRecord is the
project-lifecycle representation used by this first API slice; it does not
replace IFC staging or canonical engineering-object promotion.

## HTTP API

Create the app by injecting a lifecycle service and an authorization callback:

```python
from tessera_api import create_app
from tessera_core.project_service import ProjectLifecycleService
from tessera_core.versioning import ProjectVersionStore

service = ProjectLifecycleService(ProjectVersionStore("tessera.sqlite"))
app = create_app(service, authorize=trusted_authorization_policy)
```

The callback receives principal, HTTP method, and URL path. It must authenticate
the principal using a trusted identity boundary and authorize the operation.
The `X-Tessera-Principal` header is only an identity handoff contract; it is
not authentication by itself. Do not expose this API directly to an untrusted
network without a trusted authentication gateway and project-scoped policy.

Endpoints:

- `POST /api/v1/projects`
- `GET /api/v1/projects/{project_id}`
- `GET /api/v1/projects/{project_id}/records`
- `GET /api/v1/projects/{project_id}/records/{record_id}`
- `POST /api/v1/projects/{project_id}/elements`
- `POST /api/v1/projects/{project_id}/document-revisions`
- `POST /api/v1/projects/{project_id}/calculation-revisions`
- `POST /api/v1/projects/{project_id}/inspections`
- `POST /api/v1/projects/{project_id}/observations`
- `POST /api/v1/projects/{project_id}/rfis`
- `POST /api/v1/projects/{project_id}/ncrs`
- `POST /api/v1/projects/{project_id}/engineering-decisions`
- `POST /api/v1/projects/{project_id}/changes`



## Revision dependency tracking

`RecordDependencyRecord` stores a directed relationship in which the downstream
record depends on the upstream record. Supported relationship types are
`derived_from`, `references`, `verified_against`, and `supersedes`.
Both endpoints must already exist in the same project. Duplicate edges and
cycles are rejected.

- `POST /api/v1/projects/{project_id}/dependencies` creates an immutable edge.
- `GET /api/v1/projects/{project_id}/dependencies/impact/{record_id}` traverses
  downstream dependencies and returns direct and transitive potentially
  affected records, dependency paths, and impact depth.

Impact results are advisory invalidation candidates, not automatic stale-state
decisions. A changed structural input may affect calculations and drawings;
the responsible workflow must still determine whether recomputation,
re-verification, drawing revision, and human approval are required. No record
is silently withdrawn or re-certified by this traversal.

## Evidence storage

Binary evidence is stored outside the SQLite revision snapshots in an injected
`EvidenceBlobStore`. The first implementation uses a local filesystem
content-addressed layout:

`<evidence-root>/<sha256-prefix>/<sha256>`

The project snapshot stores only immutable evidence metadata: project-scoped
evidence ID, sanitized filename, media type, byte size, SHA-256 digest, creator,
timestamp, and linked project-record IDs. A document revision may reference an
evidence record; its declared SHA-256 must match the stored evidence digest.
Inspection, observation, calculation, and decision evidence links must resolve
to evidence records before they can be committed.

The API accepts raw binary request bodies to avoid a multipart dependency:

- `POST /api/v1/projects/{project_id}/evidence`
  - Body: raw file bytes
  - Headers: `X-Filename`, `Content-Type`, authenticated principal
  - Optional repeated query parameter: `related_record_ids`
  - Default maximum upload size: 25 MiB (configurable on EvidenceBlobStore)
- `GET /api/v1/projects/{project_id}/evidence/{evidence_id}`
  - Returns the original bytes as an attachment
  - Includes SHA-256 in `ETag` and `X-Content-SHA256`

The default storage adapter is intended for local/offline deployments and
single-node use. Production deployments still need storage backup/restore,
quota management, malware scanning, retention policy, object-store adapter
support, and garbage collection for orphaned blobs. Content addressing detects
corruption on read; it does not provide encryption, access control, or a
digital signature by itself. Project authorization is enforced by the API's
injected policy.

## Authority and assurance boundaries

- The API persists records; it does not infer engineering correctness.
- A released document record is a workflow status, not a cryptographic signature.
- An engineering decision requires an explicit approver identity but does not
  authenticate that identity; the deployment authorization policy must do so.
- CAL integration remains in the existing Tessera CAL adapter boundary.
- A CAL PASS is not a design approval.
- No endpoint in this increment autonomously approves or releases a design.
- AI agents are not granted authority by this data model.

## Verification

`tests/test_project_lifecycle_api.py` covers project creation, structural
element registration, drawing revision linkage, inspection linkage, immutable
revision history, duplicate IDs, mismatched project IDs, missing relationships,
and authorization denial. Evidence tests cover bounded uploads, content-addressed retrieval, hash integrity, idempotent retries, project scoping, document-to-blob digest matching, and dependency traversal/cycle rejection.

Install the API extra with the test extra:

```bash
python -m pip install -e ".[test,api]"
python -m pytest -q
```

This increment is an API and record-contract foundation. It is not yet a
production multi-tenant service, a mobile offline synchronization engine, a
complete permission system, or a normalized enterprise project database.
