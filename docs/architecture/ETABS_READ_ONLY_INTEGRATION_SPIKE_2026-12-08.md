# ETABS Read-Only Integration Spike — 2026-12-08

**Status:** Adapter contract and result normalizer implemented; live Windows/ETABS connection not yet implemented or tested.

## Why this is the next adapter

Tessera's OpenSeesPy vertical slice proves the headless workflow. The next commercial-software boundary is ETABS, initially as a read-only source of independently produced model and analysis results.

## Vendor/API findings

- CSI provides an API for ETABS, SAP2000, CSiBridge and SAFE, with supported client languages including Python, C#, VBA and others: https://www.csiamerica.com/developer
- CSI states the API is included with licensed ETABS/SAP2000 copies; developer-network membership adds technical support for API developers: https://www.csiamerica.com/developer/csidn
- ETABS v22.0.0 moved the ETABS API and cross-product API libraries to .NET Standard 2.0. The same release notes state that the Remote API feature for starting or connecting to ETABS on a remote computer was disabled: https://www.csiamerica.com/software/ETABS/22/ReleaseNotesETABSv2200.pdf
- CSI's API references document application start/visibility controls and result extraction methods such as FrameForce and BaseReact. The installed ETABS 22 API help and DLL must remain the version authority when implementing the live bridge:
  - https://docs.csiamerica.com/help-files/etabs-api-2016/html/71969c93-c05e-01ee-c35a-50c7abc20b89.htm
  - https://docs.csiamerica.com/help-files/etabs-api-2016/html/87689f3e-4175-1627-618b-c4ebae5e89b5.htm
  - https://docs.csiamerica.com/help-files/etabs-api-2016/html/b1b7816f-970b-afe9-c188-1b528722134a.htm

**Deployment consequence:** A local Windows ETABS process can be automated through its installed API and may be hidden from the desktop. Do not assume ETABS 22 can be operated as a remote, serverless solver. The current spike does not claim that.

## Implemented adapter contract

File: `src/tessera_adapters/etabs_readonly.py`

The adapter accepts an injected bridge with a narrow surface:
- open an existing model file;
- report ETABS/API identity;
- report current force/length/temperature units;
- select an output case;
- extract frame-force arrays;
- extract base-reaction arrays.

The adapter normalizes arrays into stable row records, checks return codes, checks result-array lengths and finite numeric values, preserves source units, and fingerprints the extracted payload.

It explicitly reports:
- `model_mutated = false`;
- `analysis_executed = false`;
- `saved_to_source_model = false`;
- `result_selection_state_modified = true`.

The bridge must clear prior output selections before selecting each requested case. This changes the active result-selection state in the ETABS session, but the adapter does not edit structural model properties, run analysis or save the source model.

## Verification

Fake-bridge contract tests verify:
- normalized frame forces and base reactions for multiple cases;
- model/API identity and unit provenance;
- nonzero API return-code rejection;
- mismatched array and non-finite value rejection;
- no model edit, analysis-run or save calls through the adapter surface;
- explicit reporting of result-selection state change.

These are adapter contract tests, **not a live ETABS test**. They do not establish COM/.NET binding compatibility with an installed ETABS build.

## Live integration still required

On a Windows host with the licensed ETABS 22 installation:
1. confirm installed ETABS build, bitness, API DLL path and API version;
2. implement the concrete local bridge using the installed CSI API;
3. open a copy of a known ETABS model, never the sole production original;
4. extract units, frame forces and base reactions for named load cases;
5. compare selected results with the matching Tessera/OpenSeesPy model only after confirming geometry, releases, restraints, loads, mass source, analysis options and sign conventions;
6. record API return codes, model path/fingerprint, ETABS build, units and selected cases;
7. verify that the source model file hash is unchanged.

Do not compare results merely because both programs report values with similar names. ETABS and OpenSeesPy models must first be shown to represent the same idealised structural problem.

## Non-claims

No live ETABS connection, ETABS model import/export, ETABS model editing, remote ETABS execution, design-code equivalence, or physical validation has been demonstrated.
