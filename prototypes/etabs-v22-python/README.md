# ETABS v22 Python adapter PoC

Status: scaffold and contract design only. Real ETABS connectivity is not yet tested because ETABS v22 is not installed in the development environment.

## Objective

Connect to an already-open ETABS v22 instance from Python on the same Windows machine, inspect the active model without modifying it, and return a stable JSON result that can be consumed by Tessera and a Dify workflow.

## First vertical slice

1. Attach to an active ETABS v22 instance.
2. Read API/software version and active model path.
3. Read present units.
4. Read story names, elevations and heights.
5. Normalize the result into Tessera's versioned JSON contract.
6. Return structured errors if ETABS is unavailable or the API call fails.

The first milestone is read-only. No model edits, save operations, analysis runs, design commands or model generation are in scope until connection and inspection are verified.

## Platform

- Windows host with ETABS v22 installed.
- Python installed on the same host.
- CSI ETABS API distributed with the installed ETABS version.
- Dify may run in Docker, but it must call the Windows host bridge; ETABS COM/.NET objects must not be accessed directly from a Linux Dify container.

CSI documents Python as a supported API language and describes the API as shared across ETABS, SAP2000, CSiBridge and SAFE from the supported API generations. The installed v22 API help/CHM and DLLs are the authoritative source for exact method signatures. See the CSI developer page: https://www.csiamerica.com/developer

## Planned modules

- `src/tessera_etabs/contracts.py`: normalized result/error dataclasses and JSON serialization.
- `src/tessera_etabs/port.py`: narrow protocol for the operations needed by the PoC.
- `src/tessera_etabs/mock.py`: deterministic mock for CI and contract tests without ETABS.
- `src/tessera_etabs/com_adapter.py`: real Windows adapter; implement against the exact installed v22 API signatures after installation.
- `examples/inspect_active_model.py`: read-only inspection command.
- `tests/`: mock-backed contract tests.

## Safety rules

- Attach to the active instance only for POC-01; do not launch or close ETABS automatically.
- Read-only operations only.
- Do not save or overwrite the user's model.
- Do not silently change units, load cases, combinations, selections or analysis settings.
- Return API error codes and operation names in structured errors.
- Any future modifying operation must require an explicit operation request and a separate approval gate.

## Acceptance criteria

- Mock contract tests pass on any OS.
- On Windows with ETABS v22 installed, the adapter attaches to an open instance.
- Returned JSON identifies software/API version, model path, units and story data.
- No model state is changed by the inspection workflow.
- Dify can call the bridge and receive the same normalized response.
