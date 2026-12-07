# ETABS 22.5.0 Python adapter PoC

Status: scaffold and contract design only. The target version is ETABS 22.5.0. Real connectivity is not yet tested because ETABS is not installed in the development environment.

## Compatibility decision

- Target exactly **ETABS 22.5.0 (64-bit unless the installation differs)**.
- Do not use BHoM's ETABS Toolkit as the adapter implementation for this target: its published compatibility list excludes ETABS 22.0.0 through 22.6.0, including 22.5.0.
- Use the CSI API files and API help installed with ETABS 22.5.0 as the authority for method signatures and runtime requirements.
- Do not assume that examples written for ETABS 22.7.0, v23, or later are binary/API compatible with 22.5.0.
- Keep BHoM as a possible reference for object mapping and other integrations, not a runtime dependency for this ETABS adapter.

Compatibility evidence: https://github.com/BHoM/ETABS_Toolkit

## Objective

Connect to an already-open ETABS 22.5.0 instance from Python on the same Windows machine, inspect the active model without modifying it, and return a stable JSON result that can be consumed by Tessera and a Dify workflow.

## First vertical slice

1. Attach to an active ETABS 22.5.0 instance.
2. Read API/software version and active model path.
3. Read present units without changing them.
4. Read story names, elevations and heights.
5. Normalize the result into Tessera's versioned JSON contract.
6. Return structured errors if ETABS is unavailable or an API call fails.

The first milestone is read-only. No model edits, save operations, analysis runs, design commands or model generation are in scope until connection and inspection are verified.

## Platform

- Windows host with ETABS 22.5.0 installed.
- Python installed on the same host.
- CSI ETABS API distributed with that exact installation.
- Dify may run in Docker, but it must call the Windows host bridge; ETABS COM/.NET objects must not be accessed directly from a Linux Dify container.

CSI documents Python as a supported API language and describes a consistent API across ETABS, SAP2000, CSiBridge and SAFE. The installed v22.5.0 API help/CHM, registered type library and DLLs are authoritative for exact method signatures and runtime compatibility. See https://www.csiamerica.com/developer.

A COM attachment approach is the initial candidate because CSI API examples commonly attach to an already-running ETABS instance through the CSI API helper/COM registration. The exact ProgID, type-library namespace, helper interface and Python package/runtime combination must be checked on the actual 22.5.0 installation before implementation. Do not silently fall back to launching another ETABS process.

## Planned modules

- `src/tessera_etabs/contracts.py`: normalized result/error dataclasses and JSON serialization.
- `src/tessera_etabs/port.py`: narrow protocol for the operations needed by the PoC.
- `src/tessera_etabs/mock.py`: deterministic mock for CI and contract tests without ETABS.
- `src/tessera_etabs/com_adapter.py`: real Windows adapter; implement only after inspecting the exact installed 22.5.0 API signatures and runtime.
- `examples/inspect_active_model.py`: read-only inspection command.
- `tests/`: mock-backed contract tests plus Windows integration tests when ETABS is available.

## Safety rules

- Attach to the active instance only for POC-01; do not launch or close ETABS automatically.
- Read-only operations only.
- Do not save or overwrite the user's model.
- Do not silently change units, load cases, combinations, selections or analysis settings.
- Return API error codes and operation names in structured errors.
- Any future modifying operation must require an explicit operation request and a separate approval gate.

## Acceptance criteria

- Mock contract tests pass on any OS.
- On Windows with ETABS 22.5.0 installed, the adapter attaches to the intended open instance.
- Returned JSON identifies software/API version, model path, unchanged present units and story data.
- No model state is changed by the inspection workflow.
- Dify can call the bridge and receive the same normalized response.
- A Windows integration-test record captures the exact ETABS build, Python version, bitness, API runtime, and connection method.
