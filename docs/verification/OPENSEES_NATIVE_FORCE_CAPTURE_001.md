# OpenSeesPy Native Element-Force Capture 001

**Status:** Prototype; not promoted to a runtime adapter.  
**Branch:** feature/opensees-native-force-capture-001

## Purpose

Capture the raw result of OpenSeesPy's element response query
`eleResponse(element_tag, "localForce")` into a deterministic, hash-bound
artifact. Preserve the solver response as returned; do not infer vector layout
or engineering meaning from the tag alone.

## Contract

Each element declaration requires:
- native element tag;
- exact element formulation identifier;
- expected response-vector length;
- versioned response-layout identifier;
- local-axis convention identifier.

The artifact binds:
- OpenSeesPy version;
- externally supplied analysis-result SHA-256;
- model-fingerprint SHA-256;
- load-case identity;
- declared units;
- raw response vectors;
- canonical artifact SHA-256.

Rows are sorted by element tag before hashing, so declaration order does not
change the artifact digest.

## Deliberate limitations

This prototype does **not**:
- run an analysis or prove that the supplied result digest identifies the
  current OpenSees domain state;
- authenticate the solver executable or its build;
- provide a general force-vector interpretation registry;
- transform local forces into global axes;
- recover element section forces at interior stations;
- reconstruct distributed-load effects or a continuous moment diagram;
- independently verify the complete assembled model equilibrium or compare
  against a second solver;
- authorize a W-beam F2 calculation or issue a CAL verdict.

The live cantilever fixture checks the six-entry response against the
analytical end-action magnitudes and the equal/opposite end-shear relation.
This is a bounded regression for one 2D `elasticBeamColumn` formulation and
one load case, not a universal sign/layout contract.

Element-end forces alone are insufficient to establish the interior
bending-moment envelope for a member under distributed loading. The W-beam F2
adapter must continue to ABSTAIN for cases where the continuous moment diagram
is not independently established.

## Tests

`tests/test_opensees_native_force_capture.py` uses a deterministic fake
OpenSees response provider to test:
- raw vector preservation and source identity binding;
- deterministic ordering and hashing;
- missing, malformed, nonfinite and wrong-length responses;
- duplicate element tags and missing layout metadata;
- artifact tamper detection.

`tests/test_opensees_native_force_capture_live.py` runs a live 2D cantilever
analysis with OpenSeesPy 3.8.0.0 and checks the captured response against the
analytical shear and fixed-end moment magnitudes. CI has executed the full
suite on Python 3.12 and 3.13, plus an IFC-enabled Python 3.12 job.

Promotion still requires:
- supported-formulation-specific response layouts and local-axis definitions;
- distributed-load and additional element-formulation fixtures;
- independent source-to-export parity and assembled equilibrium checks;
- interior section-force sampling or a verified polynomial recovery method;
- CI execution on every declared Python/OpenSeesPy version.
