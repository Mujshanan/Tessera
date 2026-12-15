"""Run the deterministic 1D r-adaptivity reference benchmark."""
import json
from pathlib import Path

from axial_bar import run_benchmark

if __name__ == "__main__":
    result = run_benchmark()
    output = Path(__file__).with_name("results.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
