# Structural workflow manifest fixtures

**Status: illustrative, non-executable contract fixtures.**

These fixtures exercise a narrow proposed structural workflow:

1. IFC source import
2. Structural model validation
3. Linear-static analysis request
4. Result extraction
5. CAL structural verification

The manifests use `fixture://non-executable/...` implementation references. They are not connected to an IFC parser, solver, result processor, CAL implementation, or project store. The graph validates only as a typed workflow proposal. It does not produce engineering results and must not be presented as a completed analysis.

## Files

- `manifests.json`: five versioned node manifests using the current Tessera manifest schema.
- `graph.json`: a representative graph with external IFC and analysis-case inputs, typed edges, and a CAL assurance-record output.

## Current limitations intentionally visible in the fixture

The current `PortSpec` declares semantic domains, output-side provenance/domain guarantees, and input-side provenance/domain requirements. Edges are rejected when a source does not declare the guarantees required by its target. Every declared external input must also have an `ExternalInputContract` naming a source reference, domain and claimed provenance/domain guarantees; the validator checks these declarations against the target port. These are compatibility checks only: they do not inspect payload bytes, resolve the source reference, or prove that a producer actually earned its declared guarantees. The five manifests now include display names, descriptions, categories and lifecycle state. Lifecycle metadata is included in canonical serialization and therefore changes the manifest fingerprint. Deprecated versions carry an ISO sunset date and may name an exact replacement; they produce non-blocking graph-validation warnings. Disabled versions produce blocking diagnostics. Registry execution lookup accepts active manifests only and never silently substitutes another version.

The graph validator checks graph shape, declared input contracts and manifest lifecycle status; it does not validate the content or provenance of externally supplied values, approve a project, compile a production execution plan, authorize solver execution, or certify results. CAL remains a separate authority.

Run package tests:

```bash
cd packages/tessera-graph
PYTHONPATH=src python -m unittest discover -s tests -v
```
