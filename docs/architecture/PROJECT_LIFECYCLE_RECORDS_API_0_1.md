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
and authorization denial.

Install the API extra with the test extra:

```bash
python -m pip install -e ".[test,api]"
python -m pytest -q
```

This increment is an API and record-contract foundation. It is not yet a
production multi-tenant service, a mobile offline synchronization engine, a
complete permission system, or a normalized enterprise project database.
