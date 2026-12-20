# TAPE — Tessera Adaptive Proposal Engine

**Status:** Architecture proposal; implementation deferred behind P0 release gates.  
**Owner:** Tessera  
**Trust boundary:** Proposals are untrusted. CAL/CDP remains the independent certification authority.

## 1. Purpose

TAPE is the proposal and adaptation subsystem inside Tessera. It coordinates candidate generators, optimization strategies, surrogate predictors, refinement loops, and strategy selection. It may learn from prior experiments and improve its proposal policy, but it does not issue engineering verdicts or alter certification rules.

The objective is to make proposal generation increasingly autonomous without allowing the proposer to certify its own outputs.

## 2. Repository responsibility boundaries

| System | Responsibility | Must not do |
|---|---|---|
| Tessera / TAPE | Project orchestration, proposal generation, strategy adaptation, candidate packaging, execution coordination | Issue authoritative PASS/FAIL/ABSTAIN; redefine CAL policy |
| Engineering adapters | Execute declared solvers, deterministic checks, reference calculations and domain tools | Treat proposer predictions as verified results |
| MovingSpace research libraries | Supply mathematical methods, sensitivity and moving-space research capabilities through versioned interfaces | Become the general proposal orchestrator |
| CAL / CDP | Admission, independent verification, evidence integrity, history, reuse and certification decisions | Trust proposer-supplied verdicts or self-asserted scope |
| Engineer | Professional review and approval where required | Delegate professional responsibility to an agent |

The canonical CAL source-of-truth repository and supported adapter boundary must be pinned before implementation. Do not create a second CAL engine or duplicate CAL verdict/evidence semantics inside Tessera.

## 3. Current baseline and implementation gate

Existing Tessera foundations include candidate governance, CandidateManifest, revision binding, execution-envelope contracts, and a candidate-evaluation protocol in an open review branch. The current candidate-manifest implementation already enforces `MAX_DEPENDENCIES = 500`; this is not a new TAPE task.

Existing CAL-related work includes bounded agent execution, role/operation allowlists, pinned execution configuration, budgets, evidence stamping and PASS/FAIL/ABSTAIN handling. A structural-response MLP is a surrogate prototype, not a general candidate generator. GHRS–SCALE, CEGAR and MovingSpace sensitivity methods are candidate strategy integrations, not evidence of an existing unified TAPE implementation.

**Do not begin P2 proposal-platform expansion until P0 release gates are satisfied.** In particular:
- Complete exact-head review and reconciliation of the CRT revision-transfer guard and CAL integration branches.
- Complete CAL-ADV-001 adversarial evidence-integrity benchmark.
- Reconcile the integration branches and resolve dependency, security-boundary and licensing questions.
- Complete the TRUSS-001 vertical slice through the actual CAL boundary.
- Demonstrate clean-checkout execution and reproducible evidence.

A green PR check is not equivalent to a merged, released, qualified or professionally approved system.

## 4. Target architecture

```text
Tessera project + immutable revision
              |
              v
       TAPE Proposal Engine
       |        |         |
       |        |         +-- Strategy registry / scheduler
       |        +------------ Adaptive policy learner
       +--------------------- Candidate generators
              |
              v
       CandidateProposal
       (values, uncertainty, rationale,
        strategy/model versions, provenance)
              |
              v
       Tessera candidate evaluation + execution adapters
              |
              v
       CandidateManifest + exact artifact/evidence references
              |
              v
       CAL / CDP independent admission and verification
              |
              +---- PASS / FAIL / ABSTAIN
              |
              v
       Structured feedback to TAPE history
```

The feedback channel is informational. A verdict may inform strategy selection, but it must not be used as a substitute for engineering diagnosis. In particular, ABSTAIN means unresolved or insufficient evidence, not a negative design label.

## 5. Core interfaces

### 5.1 Candidate proposal

A proposal is an untrusted candidate description. Minimum fields:

- `proposal_id`
- `project_id`, `revision_id`
- `candidate_parameters`
- `uncertainty_or_search_region`
- `strategy_id`, `strategy_version`
- `model_ids_and_digests` where applicable
- `dependency_references`
- `rationale` and `known_limitations`
- `random_seed` / experiment configuration where applicable

The proposer must not supply authoritative fields such as `in_scope`, `verified`, `certified`, or a CAL verdict. Trusted registries and independent checkers establish those facts.

### 5.2 Strategy plugin contract

Each strategy exposes:
- a versioned input/output schema;
- declared capabilities and required engineering context;
- deterministic configuration and resource limits;
- explicit failure and abstention behavior;
- provenance for code, model, parameters and training/evaluation data;
- reproducible seed/configuration capture where stochastic.

Initial strategies:
1. Classical deterministic baselines.
2. Geometry and parameter-space search (including GHRS–SCALE where applicable).
3. Evolutionary / population-based optimization.
4. Surrogate-assisted search (including the CAL structural MLP only within its validated domain).
5. Sensitivity-informed search (MovingSpace methods through a pinned adapter).
6. Counterexample-guided refinement (CEGAR).

A strategy is a candidate generator or search policy, never a certification authority.

### 5.3 Adaptive policy

The policy selects among strategies using declared context, prior experiment history, cost and performance signals. It must:
- retain a deterministic baseline/fallback;
- distinguish FAIL from ABSTAIN;
- avoid training on unresolved or unaudited labels;
- record policy/model revisions and decision rationale;
- support offline evaluation and rollback;
- avoid optimizing solely for the frequency of PASS verdicts.

## 6. Adaptation levels

| Level | Capability | Release condition |
|---|---|---|
| L1 — operational | Tune search parameters, candidate distributions, budgets and strategy scheduling | Reproducible bounded experiments |
| L2 — strategic | Select or compose versioned strategies and surrogate models | Held-out evaluation against fixed baselines |
| L3 — architectural | Propose new algorithms, code or strategy implementations | Sandboxed tests, independent review, signed/versioned release and rollback |

L3 may generate proposed changes to TAPE itself. It cannot directly modify CAL trust roots, verifier identities, acceptance criteria, evidence schemas, authorization policies or certification semantics.

## 7. History and evidence continuity

Every adaptation creates an immutable event linked to:
- prior and resulting proposer revision;
- code, model, configuration and dependency digests;
- training/evaluation dataset identities and provenance;
- experiment inputs, seeds, budgets and outputs;
- candidate and artifact references;
- relevant verifier and CAL evidence references.

Evidence is bound to the engineering artifact and its declared dependency closure, not merely to the proposer version. A proposer update must not silently transfer certification to a new artifact. Conversely, a proposer update alone must not automatically invalidate unrelated evidence. Reuse, recertification and withdrawal are decided by the existing CAL/CDP contracts and their verified preservation conditions.

TAPE records and consumes reuse dispositions; it does not grant reuse permission.

## 8. Learning semantics

| Independent outcome | Permitted learning interpretation |
|---|---|
| PASS | Successful candidate only within the audited scope and reference-verdict conditions |
| FAIL | Verified violation; retain the specific failure class and applicable scope |
| ABSTAIN | Unresolved, incomplete or unsupported; isolate from negative/positive training labels |

Do not reward a proposer for eliciting PASS at any cost. Optimize a multi-objective engineering function including performance, robustness, cost, constraint satisfaction, evidence completeness and generalization. Certification integrity is a hard constraint, not a tunable reward.

## 9. Evaluation plan

Compare at least four systems under matched engineering problems and compute budgets:

A. Fixed classical optimizer.  
B. Fixed learned/surrogate-assisted proposer.  
C. Adaptive strategy selector with immutable strategies.  
D. Self-modifying proposer with versioned changes and independent certification.

Evaluate:
- engineering objective and feasibility;
- compute and solver-call cost;
- generalization to held-out designs/projects;
- proposal diversity and convergence;
- false-feasible rate under independent audit;
- evidence completeness and provenance integrity;
- stale/replayed/substituted evidence rejection;
- adaptation rollback and reproducibility;
- certification continuity across many proposer revisions.

Inject model drift, dependency changes, corrupted manifests, incomplete diagnostics, scope changes, altered verifier artifacts and malicious proposer metadata. Report coverage and assumptions; passing a finite fault-injection suite is not a universal safety proof.

## 10. Delivery sequence

### P0 — finish existing release blockers first
No TAPE platform expansion in this phase.

### P1 — bounded proposal vertical slice
After P0:
1. Reconcile and merge the candidate-evaluation contract.
2. Implement a minimal TAPE registry and deterministic engine wrapper.
3. Integrate one classical strategy and one domain strategy.
4. Emit existing CandidateManifest/evidence contracts without changing their semantics.
5. Run through the real CAL boundary.

### P2 — adaptive strategy selection
1. Add experiment history and versioned strategy registry.
2. Add surrogate-assisted and sensitivity-informed strategies within declared domains.
3. Add offline policy evaluation and deterministic fallback.
4. Demonstrate improvement over fixed baselines.

### P3 — controlled self-modification
1. Generate candidate code/strategy changes in an isolated environment.
2. Run static, unit, property, adversarial and engineering regression tests.
3. Evaluate on held-out problems and resource budgets.
4. Require independent approval for promotion; support signed versions and rollback.
5. Prohibit modification of certification trust roots and semantics.

### P4 — certification continuity research
Formalize and test evidence reuse, recertification and withdrawal across proposer revisions. State the trusted computing base and evidence-soundness assumptions explicitly.

## 11. Initial acceptance criteria

TAPE v0 is not complete until:
- proposals are reproducible and versioned;
- no proposer-controlled field can establish scope or certification;
- candidate outputs bind to exact project revision and dependencies;
- the engine supports at least two interchangeable strategies;
- FAIL and ABSTAIN remain semantically distinct;
- adaptation events are immutable and auditable;
- the deterministic fallback is exercised;
- candidate evaluation runs through the real CAL boundary;
- stale, replayed and altered evidence cannot produce PASS;
- all claims are bounded to the tested template and verifier assumptions.

## 12. Explicit non-goals

TAPE v0 does not attempt:
- unrestricted self-modifying production agents;
- autonomous changes to certification policy or trust roots;
- general building-code compliance;
- generalization claims from the small structural MLP prototype;
- replacing solver qualification, independent verification or engineer approval;
- merging Tessera, MovingSpace and CAL into one repository or trust domain.
