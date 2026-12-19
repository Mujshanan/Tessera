"""Generate the frozen, deterministic 100-case TB-PROD-001 candidate set."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def build_candidates(seed: int = 20261210) -> list[dict]:
    rng = random.Random(seed)
    candidates = []
    for index in range(90):
        candidates.append({
            "candidate_id": f"STD-{index + 1:03d}",
            "case_class": "ordinary",
            "span_m": round(rng.uniform(4.0, 8.0), 4),
            "rise_m": round(rng.uniform(2.2, 4.0), 4),
            "area_m2": round(rng.uniform(0.0008, 0.0016), 8),
            "load_N": round(rng.uniform(75_000.0, 150_000.0), 2),
        })
    for index in range(5):
        candidates.append({
            "candidate_id": f"NG-{index + 1:03d}",
            "case_class": "near_degenerate_geometry",
            "span_m": 6.0,
            "rise_m": round(0.08 + index * 0.01, 4),
            "area_m2": 0.001,
            "load_N": 100_000.0,
        })
    for index in range(5):
        candidates.append({
            "candidate_id": f"INV-{index + 1:03d}",
            "case_class": "deliberately_invalid",
            "span_m": 6.0,
            "rise_m": 3.0,
            "area_m2": 0.0,
            "load_N": 100_000.0,
        })
    return candidates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--count", type=int, default=100, help="Prefix length: 1 for Stage 0, 100 for Stage 1")
    args = parser.parse_args()
    if args.count < 1 or args.count > 100:
        parser.error("--count must be between 1 and 100")
    candidates = build_candidates(args.seed)[:args.count]
    args.output.write_text(json.dumps({
        "benchmark_id": "TB-PROD-001",
        "candidate_set_version": "0.1",
        "seed": args.seed,
        "candidates": candidates,
    }, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
