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

The current `PortSpec` now declares a semantic `domain`, output-side `provenance_guarantees` and `domain_guarantees`, and input-side `provenance_requirements` and `domain_requirements`. Connections are rejected when the target requires a lineage token or domain qualifier the source does not guarantee, or when explicitly named domains differ. These are contract declarations only: this structural validator does not inspect payload bytes or prove that a producer actually earned its declared guarantees. The current manifest model still lacks display name, description, category and deprecation metadata.

The current graph validator checks graph shape and declared input references; it does not validate the content or provenance of externally supplied values, approve a project, compile a production execution plan, authorize solver execution, or certify results. CAL remains a separate authority.

Run package tests:

```bash
cd packages/tessera-graph
PYTHONPATH=src python -m unittest discover -s tests -v
```
