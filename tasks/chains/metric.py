# /// script
# dependencies = []
# ///
"""Harbor dataset metric: aggregate Yuka's multi-dimensional rewards.

Harbor runs ``uv run metric.py -i rewards.jsonl -o metric.json`` after a job. Each line is a
trial's reward dict (or null). We report, per reward key, the mean (missing counted as 0, as
Harbor does) and a strict pass rate on the binary ``reward`` key, plus counts.
"""

import argparse
import json
from pathlib import Path


def main(input_path: Path, output_path: Path) -> None:
    rows = [json.loads(line) for line in input_path.read_text().splitlines() if line.strip()]
    n = len(rows)
    keys = sorted({k for r in rows if isinstance(r, dict) for k in r})
    out: dict[str, float | int] = {"n_trials": n, "n_missing": sum(1 for r in rows if not r)}
    for k in keys:
        vals = [float(r.get(k, 0) or 0) if isinstance(r, dict) else 0.0 for r in rows]
        out[f"mean_{k}" if k != "reward" else "mean"] = sum(vals) / n if n else 0.0
    rewards = [float(r.get("reward", 0) or 0) if isinstance(r, dict) else 0.0 for r in rows]
    out["pass_rate"] = (sum(1 for v in rewards if v >= 1.0) / n) if n else 0.0
    output_path.write_text(json.dumps(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-i", "--input-path", type=Path, required=True)
    ap.add_argument("-o", "--output-path", type=Path, required=True)
    args = ap.parse_args()
    main(args.input_path, args.output_path)
