# Tessera Dify Fork and Adaptation Strategy

Status: prototype direction approved for evaluation; not a production architecture freeze.

## Decision

Use a controlled fork of the upstream Dify repository as the initial workflow-authoring and orchestration workbench for Tessera. Modify only the parts needed to test Tessera's project/workflow experience. Keep the Dify fork in a separate repository; do not copy the Dify monorepo into the Tessera repository.

This revises the earlier adapter-only experiment. The existing Tessera VS Code bridge remains useful as an integration seam and can be extended for ETABS.

## Why this approach

- Reuses a working visual workflow editor and deployment stack.
- Allows direct experiments with the graph UX instead of recreating it before validating requirements.
- Keeps a real upstream baseline, making it possible to compare custom changes and periodically rebase.
- Allows Tessera to replace individual Dify components later without rewriting the engineering integration layer.

## Repository topology

Recommended repositories:

- `langgenius/dify`: upstream, read-only remote.
- `Mujshanan/dify-tessera`: proposed personal fork for prototype modifications (create through GitHub's Fork action).
- `Mujshanan/Tessera`: Tessera-owned contracts, engineering adapters, project model, execution services, tests and integration documentation.

The Dify fork should retain an `upstream` remote pointing to `langgenius/dify` and a separate development branch for Tessera changes. Do not rename or rewrite upstream history. Record the exact upstream commit used for each tested build.

## Modification policy

### Allowed first-wave experiments

1. Add a Tessera integration entry point or dedicated navigation item, while retaining Dify attribution and required copyright notices.
2. Add a Tessera-facing workflow template for the ETABS v22 inspection PoC.
3. Add a Tessera custom tool/plugin or HTTP adapter that calls the Tessera ETABS bridge.
4. Add narrowly scoped UI affordances for project context and typed structural inputs, initially as an experiment.
5. Add integration tests for the Dify-to-Tessera request/response contract.

### Keep out of the Dify fork

- The authoritative `.tessera` project file and its SQLite/artifact store.
- Tessera's canonical node/port/workflow contracts.
- Engineering object identity, revisions, approvals and traceability.
- The ETABS API implementation and other structural-engineering calculations.
- Long-term execution provenance and engineering result validation.

These remain Tessera-owned services. Dify may author and temporarily orchestrate a PoC workflow, but it must not become the authoritative engineering project store or the only implementation of Tessera's runtime semantics.

## License and distribution gate

The current Dify LICENSE is a modified Apache 2.0 license with additional conditions. In particular, it restricts removing or modifying Dify frontend logos/copyright notices and operating a multi-tenant environment without a commercial licence. The exact conditions must be rechecked against the upstream LICENSE at the commit being forked.

Consequences:

- For the local PoC, use one Dify workspace per local installation; represent individual Tessera projects in Tessera-owned project metadata rather than creating a Dify workspace for every project. Revisit this mapping before any shared or hosted deployment.
- Keep Dify branding and copyright notices in the prototype UI.
- Do not represent a modified Dify frontend as a fully Tessera-branded product.
- Do not deploy one Dify instance as a multi-customer/multi-workspace SaaS without written licensing clearance.
- Before commercial distribution, customer-hosted multi-workspace deployment, or rebranding, obtain legal review and written clarification/licensing from Dify where required.
- Preserve upstream license files and notices in any distributed fork.

This is an engineering decision record, not legal advice.

## Architecture boundary

For the first PoC:

Dify workflow -> HTTP/tool node -> Tessera local bridge -> Python ETABS v22 adapter -> ETABS.

Dify handles workflow authoring and the pilot's orchestration. Tessera owns the bridge contract, ETABS adapter, validation, normalized result schema and later project/run provenance. The ETABS API is accessed on the Windows host where ETABS is installed; a Linux/Docker Dify container must call the host bridge through an explicitly configured and firewalled route.

The existing VS Code bridge is a prototype transport, not a production security boundary. Before allowing arbitrary code execution or external network access, it requires sandboxing, scoped credentials, run limits, audit logs and explicit execution permissions.

## Fork workflow

1. Create `Mujshanan/dify-tessera` using GitHub's Fork action; do not import the source into Tessera.
2. Pin the upstream commit and record the Dify LICENSE.
3. Build and run the unmodified fork first.
4. Create a Tessera customization branch.
5. Make one narrow change at a time; keep each change in a small commit.
6. Add the ETABS workflow integration through a plugin/tool or HTTP adapter before changing Dify's execution internals.
7. Run Dify's targeted checks for touched frontend/backend paths.
8. Periodically merge/rebase upstream changes into the fork and resolve only the small Tessera patch set.
9. Keep Tessera runtime and project-service tests independent of Dify.

## Acceptance gates

- G1: unmodified Dify fork starts locally from source or Docker.
- G2: an unmodified workflow can call the Tessera HTTP bridge.
- G3: a Tessera ETABS inspection workflow returns normalized model metadata.
- G4: the minimum UI customization is demonstrated without removing Dify attribution.
- G5: upstream synchronization and targeted tests are repeatable.
- G6: licensing/distribution review is complete before rebranding or multi-tenant deployment.

## Explicit non-goals

- Rewriting Dify.
- Copying Dify source into the Tessera monorepo.
- Making Dify the owner of Tessera's project file or engineering domain model.
- Replacing Tessera's eventual execution runtime with Dify internals by default.
- Building structural design/optimization nodes before the ETABS connection and read-only inspection path is validated.
