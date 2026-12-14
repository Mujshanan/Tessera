# Structural node contracts 0.1

## Scope

This contract package is the first public schema layer for the nine-node M3
truss workflow. It is intentionally limited to the current three-member,
2D truss project schema. It does not claim support for arbitrary structures,
design-code checks, or cross-unit solver internals.

## Canonical unit policy

The project boundary uses SI units only:

| Quantity | Canonical field | Unit |
|---|---|---|
| Span and rise | `span_m`, `rise_m` | m |
| Member area | `area_m2` | m² |
| Elastic modulus | `elastic_modulus_pa` | Pa |
| Steel density | `steel_density_kg_m3` | kg/m³ |
| Applied load | `load_N` | N |

Adapters may accept alternate units only by converting explicitly to canonical
SI before project snapshot creation. The current conversion helper supports
m/mm, m²/mm², Pa/MPa/GPa and N/kN. It rejects unknown units, booleans,
non-finite values and implicit conversions. No conversion is inferred from a
field name or magnitude.

## Node contract catalogue

The machine-readable catalogue is `tessera_core.structural_contracts.NODE_CONTRACTS`.
Each entry binds a node type, semantic version, implementation reference, and
named input/output ports. The first release mirrors the existing graph's nine
node identifiers and v1 implementation references. Contract schema version:
`TESSERA-NODE-CONTRACTS-0.1`.

The catalogue is currently a Python contract registry, not yet a standalone
JSON Schema publication. The next contract revision must bind the catalogue
fingerprint into the canonical graph snapshot and execution evidence before
external node packages are considered stable.

## Validation rules

- Required fields are explicit; the M3 structure and load objects reject
  unknown or missing keys.
- Numeric engineering inputs must be finite; positive fields reject zero and
  negative values; booleans are never accepted as numbers.
- Load node and direction are constrained by the current M3 model schema.
- Golden vectors cover supported unit conversions, analytical model geometry,
  gross steel volume and mass.
- Negative vectors cover invalid numeric values, unsupported units, wrong load
  identity and unexpected fields.

## Compatibility policy

- A change to port names, data types, semantic domains, units, requiredness,
  positivity constraints, or interpretation is a breaking contract change:
  increment the major node contract version (for example v1 to v2).
- Adding an optional input or output with a documented default may be minor,
  provided old graphs retain identical behavior.
- Documentation-only clarifications that do not change semantics are patch
  changes.
- A runtime must reject an unknown major version; it must not silently coerce.
- Any unit migration must be explicit, deterministic, tested by golden vectors,
  and recorded in the graph/revision migration evidence.
- The current node implementation references remain v1; this document does
  not silently upgrade their runtime semantics.

## Validation status

The test suite in `tests/test_structural_contracts.py` validates registry
coverage, SI metadata, conversions, golden model/quantity vectors and
adversarial input rejection. CI is the execution authority; documentation and
this source file alone do not constitute a passing validation claim.


## Graph and evidence binding

The canonical registry has a deterministic SHA-256 fingerprint. The structural
workflow embeds both the contract schema identifier and this fingerprint in the
graph source, which is part of the canonical graph fingerprint (unlike editor
layout metadata). The graph fingerprint and contract fingerprint are then
included in the execution rules fingerprint and the hash-protected evidence
record's context fingerprints. Review reports expose both fingerprints.

A change to any node port/domain/unit/requiredness/semantic version or project
field contract therefore changes the registry fingerprint; because the value is
embedded in graph source, it also changes graph identity and downstream evidence
identity. Historical evidence retains the fingerprints used at execution time.
