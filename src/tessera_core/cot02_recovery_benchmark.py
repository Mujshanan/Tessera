"""M0-M3 comparison for COT-02 exact load/area scaling recovery.

Wall-clock timings are descriptive only. CI asserts correctness and optimizer
call counts, never speed thresholds. The benchmark compares the same target
problem and records source-solve cost separately from target recovery.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from time import perf_counter
from typing import Any

from tessera_core.benchmarks import three_member_truss
from tessera_core.cot02_optimality import (
    COT02Problem,
    certificate_for_cot02_candidate,
    solve_cot02_compliance_sizing,
    transport_load_scale,
    verify_cot02_certificate,
)


def _model(load_n: float) -> dict[str, Any]:
    return three_member_truss(load_n).to_opensees_truss_adapter_dict()


def _provenance_digest(model: dict[str, Any], problem: COT02Problem,
                       certificate: dict[str, Any]) -> str:
    payload = {
        "model": model,
        "problem": {
            "area_min_m2": problem.area_min_m2,
            "area_max_m2": problem.area_max_m2,
            "max_vertical_displacement_m": problem.max_vertical_displacement_m,
            "revision_id": problem.revision_id,
        },
        "candidate": certificate.get("areas_m2"),
        "candidate_sha256": certificate.get("candidate_sha256"),
        "binding_sha256": certificate.get("binding_sha256"),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                         default=lambda value: list(value) if isinstance(value, tuple) else value)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def run_cot02_recovery_benchmark(
    *, gamma: float = 1.25, source_load_n: float = 100_000.0,
) -> dict[str, Any]:
    """Run M0 cold, M1 warm, M2 sensitivity candidate, and M3 certificate transport."""
    if gamma <= 0.0:
        raise ValueError("GAMMA_MUST_BE_POSITIVE")
    source_model = _model(source_load_n)
    source_problem = COT02Problem(revision_id="COT02-BENCH-SOURCE")
    t0 = perf_counter()
    source_certificate, source_verification = solve_cot02_compliance_sizing(
        source_model, source_problem
    )
    source_seconds = perf_counter() - t0
    if source_verification["status"] != "PASS":
        raise RuntimeError("SOURCE_CERTIFICATE_NOT_VERIFIED")

    target_model = _model(gamma * source_load_n)
    target_problem = COT02Problem(
        area_min_m2=gamma * source_problem.area_min_m2,
        area_max_m2=gamma * source_problem.area_max_m2,
        max_vertical_displacement_m=source_problem.max_vertical_displacement_m,
        revision_id="COT02-BENCH-TARGET",
    )
    methods: dict[str, dict[str, Any]] = {}

    # M0: cold target solve.
    start = perf_counter()
    m0_cert, m0_initial_check = solve_cot02_compliance_sizing(
        target_model, target_problem
    )
    m0_candidate_and_initial_check_s = perf_counter() - start
    start = perf_counter()
    m0_check = verify_cot02_certificate(target_model, target_problem, m0_cert)
    m0_verify_s = perf_counter() - start
    start = perf_counter()
    m0_digest = _provenance_digest(target_model, target_problem, m0_cert)
    m0_provenance_s = perf_counter() - start
    methods["M0_COLD_SOLVE"] = {
        "status": m0_check["status"], "optimizer_calls": 1,
        "full_target_solves_avoided": 0,
        "candidate_and_initial_verification_seconds": m0_candidate_and_initial_check_s,
        "independent_reverification_seconds": m0_verify_s,
        "provenance_digest_seconds": m0_provenance_s,
        "provenance_sha256": m0_digest,
        "objective_m3": m0_check.get("objective_m3"),
    }

    # M1: full target solve with the source optimum as initial point.
    start = perf_counter()
    m1_cert, m1_initial_check = solve_cot02_compliance_sizing(
        target_model, target_problem,
        initial_areas_m2=source_certificate["areas_m2"],
    )
    m1_candidate_and_initial_check_s = perf_counter() - start
    start = perf_counter()
    m1_check = verify_cot02_certificate(target_model, target_problem, m1_cert)
    m1_verify_s = perf_counter() - start
    start = perf_counter()
    m1_digest = _provenance_digest(target_model, target_problem, m1_cert)
    m1_provenance_s = perf_counter() - start
    methods["M1_WARM_START"] = {
        "status": m1_check["status"], "optimizer_calls": 1,
        "full_target_solves_avoided": 0,
        "candidate_and_initial_verification_seconds": m1_candidate_and_initial_check_s,
        "independent_reverification_seconds": m1_verify_s,
        "provenance_digest_seconds": m1_provenance_s,
        "provenance_sha256": m1_digest,
        "objective_m3": m1_check.get("objective_m3"),
    }

    # M2: first-order/exact-family sensitivity candidate; reconstruct target
    # KKT evidence from target FE quantities instead of inheriting the source
    # multiplier or source certificate envelope.
    m2_areas = [gamma * float(area) for area in source_certificate["areas_m2"]]
    start = perf_counter()
    m2_cert, m2_initial_check = certificate_for_cot02_candidate(
        target_model, target_problem, m2_areas,
        transport_kind="LOAD_SCALE_SENSITIVITY_CANDIDATE",
    )
    m2_candidate_and_initial_check_s = perf_counter() - start
    start = perf_counter()
    m2_check = verify_cot02_certificate(target_model, target_problem, m2_cert)
    m2_verify_s = perf_counter() - start
    start = perf_counter()
    m2_digest = _provenance_digest(target_model, target_problem, m2_cert)
    m2_provenance_s = perf_counter() - start
    methods["M2_SENSITIVITY_CANDIDATE"] = {
        "status": m2_check["status"], "optimizer_calls": 0,
        "full_target_solves_avoided": 1,
        "candidate_and_initial_verification_seconds": m2_candidate_and_initial_check_s,
        "independent_reverification_seconds": m2_verify_s,
        "provenance_digest_seconds": m2_provenance_s,
        "provenance_sha256": m2_digest,
        "objective_m3": m2_check.get("objective_m3"),
    }

    # M3: transport the complete source witness through the declared exact map.
    start = perf_counter()
    m3_cert, m3_initial_check = transport_load_scale(
        source_model, source_problem, source_certificate,
        target_model, target_problem,
    )
    m3_transform_and_initial_check_s = perf_counter() - start
    if m3_cert is None:
        m3_check = {"status": "ABSTAIN", "reason": m3_initial_check.get("reason")}
        m3_verify_s = 0.0
        m3_provenance_s = 0.0
        m3_digest = None
    else:
        start = perf_counter()
        m3_check = verify_cot02_certificate(target_model, target_problem, m3_cert)
        m3_verify_s = perf_counter() - start
        start = perf_counter()
        m3_digest = _provenance_digest(target_model, target_problem, m3_cert)
        m3_provenance_s = perf_counter() - start
    methods["M3_CERTIFICATE_TRANSPORT"] = {
        "status": m3_check["status"], "optimizer_calls": 0,
        "full_target_solves_avoided": 1,
        "transformation_and_initial_verification_seconds": m3_transform_and_initial_check_s,
        "independent_reverification_seconds": m3_verify_s,
        "provenance_digest_seconds": m3_provenance_s,
        "provenance_sha256": m3_digest,
        "objective_m3": m3_check.get("objective_m3"),
        "transport_preconditions": m3_initial_check.get("reason", "SATISFIED"),
    }

    return {
        "benchmark": "COT-02-M0-M3",
        "source_load_N": source_load_n,
        "target_load_N": gamma * source_load_n,
        "gamma": gamma,
        "source_solve_seconds": source_seconds,
        "source_verification_status": source_verification["status"],
        "target_revision": target_problem.revision_id,
        "methods": methods,
        "interpretation": {
            "optimizer_calls": "M0 and M1 perform one target optimization; M2 and M3 perform none.",
            "timing": "Descriptive single-run wall-clock measurements; rerun and report medians for performance claims.",
            "scope": "Exact positive load/area scaling family for the restricted convex compliance problem only.",
        },
    }
