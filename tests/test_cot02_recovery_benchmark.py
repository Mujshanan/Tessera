"""Correctness and accounting tests for the COT-02 M0-M3 comparison."""
import pytest

from tessera_core.cot02_recovery_benchmark import run_cot02_recovery_benchmark


def test_m0_m3_recovery_methods_are_independently_verified_and_accounted():
    result = run_cot02_recovery_benchmark(gamma=1.25)
    methods = result["methods"]

    assert result["source_verification_status"] == "PASS"
    assert set(methods) == {
        "M0_COLD_SOLVE",
        "M1_WARM_START",
        "M2_SENSITIVITY_CANDIDATE",
        "M3_CERTIFICATE_TRANSPORT",
    }
    assert all(item["status"] == "PASS" for item in methods.values())

    assert methods["M0_COLD_SOLVE"]["optimizer_calls"] == 1
    assert methods["M1_WARM_START"]["optimizer_calls"] == 1
    assert methods["M2_SENSITIVITY_CANDIDATE"]["optimizer_calls"] == 0
    assert methods["M3_CERTIFICATE_TRANSPORT"]["optimizer_calls"] == 0
    assert methods["M2_SENSITIVITY_CANDIDATE"]["full_target_solves_avoided"] == 1
    assert methods["M3_CERTIFICATE_TRANSPORT"]["full_target_solves_avoided"] == 1

    objectives = [item["objective_m3"] for item in methods.values()]
    assert objectives == pytest.approx(objectives[0:1] * 4, rel=2e-6)

    for item in methods.values():
        assert item["independent_reverification_seconds"] >= 0.0
        assert item["provenance_digest_seconds"] >= 0.0
        assert len(item["provenance_sha256"]) == 64


def test_benchmark_rejects_nonpositive_load_scale():
    with pytest.raises(ValueError, match="GAMMA_MUST_BE_POSITIVE"):
        run_cot02_recovery_benchmark(gamma=0.0)
