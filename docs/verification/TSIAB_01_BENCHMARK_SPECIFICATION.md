# TSIAB-01 — Structural Information, Analysis and Assurance Benchmark

**Status:** benchmark specification, phase A implementation in progress.  
**Repository:** Tessera.  
**Purpose:** measure whether structural information can be represented, exchanged, interpreted, calculated and revision-verified without silently losing engineering meaning.

## 1. Research question

Can a canonical structural representation, explicit source-to-engineering identity mapping and independent numerical verification preserve the engineering meaning of a small structural model across BIM exchange and controlled revisions?

This benchmark does not presume that the proposed architecture is superior. It is designed to expose failures and compare the canonical-IR workflow with direct exchange where feasible.

## 2. Benchmark phases

### Phase A — canonical model contract and reference oracle

Use the existing three-member planar truss production example:
- three nodes;
- three axial members;
- one linear-elastic isotropic material;
- one constant gross section area;
- explicit support restraints;
- one nodal load case;
- SI units.

Deliverables:
- immutable Structural IR schema;
- JSON golden vector at `tests/fixtures/structural_ir/tsiAB01_three_member_truss.json`;
- explicit adapter at `src/tessera_adapters/structural_ir_truss.py`;
- deterministic native-ID to solver-ID maps;
- OpenSeesPy versus independent direct-stiffness comparison;
- explicit model and input hashes.

The initial adapter deliberately rejects multiple elastic moduli, multiple load cases, multiple nodal loads and load directions other than global negative Y. These are unsupported by the existing solver vertical slice and must not be silently approximated.

Phase A validates the IR and numerical adapter. It does not yet validate IFC geometry reconstruction.

### Phase B — IFC physical-model exchange

Extend the IFC fixture to include:
- project/site/building/storey hierarchy;
- physical structural members;
- placements and geometric representations;
- material and section/type relationships;
- explicit units and coordinate context;
- stable native identifiers and source snapshot provenance.

Compare exported source model data with Tessera staging output. Account for every candidate and every unsupported or failed extraction.

### Phase C — analytical reconstruction

Construct a separate analytical truss representation from the staged physical model. Do not assume a one-to-one physical/analytical mapping.

Test:
- node and member topology;
- member end connectivity;
- analytical node coordinates;
- material and section assignment;
- support conditions;
- load application and coordinate direction;
- mapping cardinality and ambiguity.

Compare the reconstructed model with an independently authored reference analytical model.

### Phase D — revision and evidence lifecycle

Introduce controlled changes:
- member section change;
- member endpoint movement;
- material modulus change;
- support restraint change;
- load magnitude/direction change;
- external GlobalId duplication or replacement.

Check that:
- affected analytical models and solver outputs are invalidated;
- affected verification and report evidence is withdrawn or marked stale;
- unaffected evidence is retained only where dependency analysis proves independence;
- every new result is bound to the exact input revision and solver/ruleset identity.

## 3. Defect injection

| Defect | Expected disposition |
|---|---|
| Missing material modulus | ABSTAIN: required engineering input is unresolved |
| Invalid or non-finite section area | FAIL: schema invariant violated |
| Unknown member endpoint | FAIL: referential integrity violated |
| Disconnected analytical member | FAIL or ABSTAIN according to whether the intended topology is known |
| Duplicate external GlobalId | ABSTAIN: identity resolution required |
| Missing support definition | ABSTAIN: analysis boundary conditions are incomplete |
| Changed section with old analysis evidence | Reject stale evidence |
| Incorrect load direction | FAIL if explicitly contradicted by the declared load case |
| Unsupported IFC geometry or entity | ABSTAIN / explicit extraction exception; never silently drop |

## 4. Metrics

| Metric | Definition |
|---|---|
| Extraction accounting | Candidate count equals extracted plus excluded count |
| Semantic preservation | Required source fields preserved or explicitly reported unsupported |
| Identity accuracy | Correct mapping of unambiguous native representations to engineering objects |
| Topology accuracy | Exact agreement of reference and reconstructed node/member connectivity |
| Geometry accuracy | Coordinate/length agreement under declared transforms and tolerances |
| Property accuracy | Correct material and section assignments, values and units |
| Numerical agreement | Solver/reference response agreement under predeclared tolerances |
| Invalidation precision | Correctly invalidated affected evidence |
| Invalidation recall | No affected stale evidence remains accepted |
| Evidence integrity | Inputs, assumptions, solver, rules and outputs are revision-bound |
| Abstention correctness | Critical unresolved conditions prevent PASS |

## 5. Acceptance rules

Targets are benchmark acceptance criteria, not published industry standards:
- 100% accounting of enumerated IFC element candidates.
- 100% correct identity mapping on deliberately unambiguous fixtures.
- 100% correct topology on reference cases.
- 100% detection of injected critical missing inputs.
- 100% rejection of stale evidence in controlled revision tests.
- numerical tolerances declared before execution and justified from solver/reference conditioning;
- no automatic PASS for unsupported, ambiguous or incomplete structural information.

A single aggregate accuracy score must not conceal a critical topology, support, unit or identity failure.

## 6. Required comparisons

Where the benchmark supports them, compare:
1. direct IFC-to-target-application exchange;
2. IFC-to-Tessera staging plus Structural IR;
3. agent-assisted interpretation without CAL verification;
4. agent-assisted interpretation with deterministic solver and CAL verification.

Report failure types and false acceptance/false abstention, not only successful conversions or elapsed time.

## 7. Reproducibility record

Each benchmark run should record:
- benchmark and fixture version;
- source IFC SHA-256 and schema;
- Tessera commit and adapter version;
- Python and IfcOpenShell versions;
- Structural IR schema version;
- coordinate and unit conventions;
- solver identity and settings;
- reference implementation identity;
- tolerances and conditioning diagnostics;
- injected defect and expected disposition;
- raw results and CAL evidence identifiers.

## 8. Explicit non-claims

Passing TSIAB-01 does not establish general IFC interoperability, production readiness, full-building analysis, design-code compliance, physical validation or professional approval. Results apply only to the declared benchmark fixtures, software versions, model classes and assumptions.
