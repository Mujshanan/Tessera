# Milestone 1 — adapter baseline verification

**Date:** 2026-12-08  
**Branch:** `milestone-1/consolidation-baseline`  
**Deepnote project:** `CAL-VILLA-QUANTITY-001 — Revision and Evidence Demo`

## Fresh execution result

Deepnote run: `eb7486c4-2088-40d0-847e-d00e9dd8cb61`

| Check | Result |
|---|---|
| Import saved cantilever adapter | PASS |
| Cantilever deflection vs Euler–Bernoulli reference | PASS |
| Cantilever rotation vs Euler–Bernoulli reference | PASS |
| Cantilever vertical reaction | PASS |
| OpenSeesPy truss vs independent direct-stiffness reference | PASS |
| Zero-area member rejected before solver execution | PASS |

Runtime: Python 3.13.18; OpenSeesPy 3.8.0.0.

## Source fingerprints

| File | SHA-256 |
|---|---|
| `src/tessera_adapters/opensees_cantilever.py` | `f5dac830615677f2cb4e780f75dacfd685de10e8fc6726853599a453ce7b38d6` |
| `src/tessera_adapters/opensees_truss.py` | `5a0e54463714f37e0fd3883c63a266344a94c6151537471eb78580ded75ef9ee` |

## Environment reproducibility finding

The first clean-kernel test failed because OpenSeesPy was not installed in the active runtime. Running the explicit dependency-install cell resolved the import issue. The dependency is now declared in `pyproject.toml` and `requirements.txt`; the repository test workflow installs the package before running tests.

## Test harness correction

The first smoke-test attempt used a JSON round-trip to clone a model. This converted integer node IDs to strings and caused the connectivity validator to fail before reaching the intended zero-area test. The test fixture was corrected to use `copy.deepcopy`. This was a test-harness defect, not an adapter change.

## Scope

This is a fresh adapter regression check for two small linear-elastic fixtures. It is not production qualification, broad structural validation, design-code verification, IFC interoperability, or professional approval.

The package-level pytest suite and GitHub Actions matrix are separate gates; do not mark them passed until their actual execution results are inspected.
