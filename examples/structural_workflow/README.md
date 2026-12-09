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

The current `PortSpec` supports type, schema version, unit, cardinality and requiredness. It does not yet encode the full proposal's provenance requirements or domain constraints. The current manifest model also lacks display name, description, category and deprecation metadata. These are contract-design gaps, not silently inferred here.

The current graph validator checks graph shape and declared input references; it does not validate the content or provenance of externally supplied values, approve a project, compile a production execution plan, authorize solver execution, or certify results. CAL remains a separate authority.

Run package tests:

```bash
cd packages/tessera-graph
PYTHONPATH=src python -m unittest discover -s tests -v
```
