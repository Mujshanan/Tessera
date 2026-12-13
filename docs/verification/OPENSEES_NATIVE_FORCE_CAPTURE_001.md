# OpenSeesPy Native Element-Force Capture 001

**Status:** Prototype; not promoted to a runtime adapter.  
**Branch:** feature/opensees-native-force-capture-001

## Purpose

Capture raw OpenSeesPy element responses into deterministic, hash-bound
artifacts while keeping response interpretation formulation-specific and
fail-closed.

## Current capture contract

The native end-force capture module queries
`eleResponse(element_tag, "localForce")` and preserves the returned vector
without assigning universal ordering or sign semantics.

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

## Interior section-response finding

The official OpenSees documentation lists `section <sectionNumber> ...` and
`integrationPoints` as supported `forceBeamColumn` element responses. Section
numbers identify integration points from node I to node J. The Element Recorder
documentation also describes `sectionX x` as selecting the section closest to
a requested physical location; it does not promise a continuously evaluated
section response at every x.

Sources:
- [Force-Based Beam Column Element](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/forceBeamColumn.html)
- [Element Recorder: section response and sectionX](https://opensees.github.io/OpenSeesDocumentation/user/manual/output/ElementRecorder.html)
- [Beam Integration: locations and weights](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/beamIntegration.html)

A live 2D `forceBeamColumn` regression now uses five-point Lobatto integration
on a 4 m cantilever under a 1 kN/m uniform transverse load. It checks the
section-force moment magnitudes at the root, midpoint integration point, and
free end against the analytical elastic values (8, 2, and 0 kN·m).

This establishes that the selected OpenSeesPy build exposes usable section
responses at those integration points for this formulation and fixture. It
does **not** establish the continuous moment envelope between integration
points, nor does it validate other integration rules, element formulations,
nonlinear states, or load patterns.

## Deliberate limitations

This prototype does **not**:
- run an analysis or prove that the supplied result digest identifies the
  current OpenSees domain state;
- authenticate the solver executable or its build;
- provide a universal force-vector interpretation registry;
- transform local forces into global axes;
- turn a finite set of section integration-point samples into a certified
  continuous moment diagram;
- independently verify complete assembled model equilibrium or compare
  against a second solver;
- authorize a W-beam F2 calculation or issue a CAL verdict.

Element-end forces alone are insufficient to establish the interior
bending-moment envelope for a member under distributed loading. Integration
point section forces are useful native samples, but maxima between samples
still require a separately justified recovery or bounding method. The W-beam
F2 adapter must continue to ABSTAIN whenever the continuous moment envelope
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
analysis with OpenSeesPy 3.8.0.0 and checks end-force magnitudes and end-shear
equilibrium against the analytical solution.

`tests/test_opensees_forcebeamcolumn_section_response_live.py` runs a live
uniform-load cantilever using `forceBeamColumn` and checks section-force
moments at three known Lobatto integration points.

The previous CI run on commit `215d02165f8733b7d2f3fdf48648c724783e9a8f`
passed Python 3.12 (107 passed, 2 skipped), Python 3.13 (107 passed, 2
skipped), and IFC-enabled Python 3.12 (109 passed). The new forceBeamColumn
section-response fixture is awaiting CI execution.

## Promotion gates

- supported-formulation-specific response layouts and local-axis definitions;
- distributed-load and additional element-formulation fixtures;
- independent source-to-export parity and assembled equilibrium checks;
- a verified continuous-force recovery or conservative envelope bound;
- CI execution on every declared Python/OpenSeesPy version.
