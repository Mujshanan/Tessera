# Tessera Plugin API v0.1

Status: Proposed contract; not yet a stable public SDK.

## Categories
- connector: controlled capabilities of an external application/service.
- skill: reusable domain procedure and constraints; does not grant permissions.
- workflow: typed workflow definitions and node implementations.
- verifier: independent evaluation of a declared result or evidence obligation.

A connector is not automatically an engineering skill; a skill is not proof of correctness.

## Manifest
Each plugin MUST declare unique reverse-DNS ID, version, Tessera API compatibility, category, entry point, capabilities, required permissions, input/output schemas, dependencies, runtime requirements, provenance/integrity digest and external-application/human-interaction requirements.

Installation MUST NOT imply execution authorization.

## Lifecycle
Conceptual lifecycle: describe, validate, prepare, execute, collect, close. The eventual SDK MUST define typed request/response objects, cancellation, timeout, error taxonomy, cleanup and idempotency. Plugins MUST NOT receive unrestricted internal database handles or evidence-ledger write access.

## Capability security
Permissions are granted by project policy and runtime authorization, never by the plugin. Examples: model.read, model.write, analysis.run, results.read, document.generate.

Plugins MUST NOT assign themselves permissions, change target revisions or verification policy, issue or alter CAL certificates, write authoritative evidence directly, approve their own outputs, or silently expand capabilities after schema changes.

## Isolation
First-party reviewed plugins may initially run in controlled worker processes. Third-party plugins SHOULD run in separate least-privilege subprocesses. A subprocess is fault isolation, not automatically a secure OS sandbox. Strong isolation requires platform controls and qualification.

## Compatibility
Pin API version, plugin version, dependencies and capability schema hashes. Changed manifests or tool schemas require revalidation. Unknown/incompatible capabilities fail closed.

## Agents
AI agents are proposal clients, not privileged plugins. They submit typed proposals referencing project, exact target revision, workflow and requested operations. Tessera performs admission and authorization. Agent reasoning is informational, not evidence of correctness.
