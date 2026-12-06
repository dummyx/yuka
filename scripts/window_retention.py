"""E53 fixed-capacity heap replay. See docs/experiments/05-benchmark-v2.md#e53.

Run with Python 3.12. Pass the E50 report CSV to include its calibrated workspaces.
"""
from __future__ import annotations

import argparse
import csv
import gc
import json
import subprocess
import sys
import tracemalloc
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def measure(workspace: Path, bursts: int) -> dict[str, int]:
    sys.path.insert(0, str(workspace.resolve()))
    from ratelimit import SlidingWindowLimiter

    now = 0.0
    gc.collect()
    tracemalloc.start()
    window = SlidingWindowLimiter(4, 1.0, clock=lambda: now)
    for burst in range(bursts):
        now = 2.0 * burst
        for _ in range(4):
            if window.allow(1) is not True:
                raise ValueError("refused an admissible request")
        if window.allow(1) is not False or window.pending() != 4:
            raise ValueError("wrong response or live count at capacity")
    gc.collect()
    live, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"peak": peak, "live": live}


def observe(job: str, trial: str, workspace: Path, repeat: int) -> dict:
    row = dict(job=job, trial=trial, repeat=repeat, peak_100=None, peak_500=None,
               live_100=None, live_500=None, peak_ratio=None, live_ratio=None, error="")
    if not workspace.is_dir():
        return dict(row, error="missing workspace")
    for count in (100, 500):
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-B", __file__, "--worker", str(workspace), str(count)],
                capture_output=True, text=True, timeout=20,
            )
        except subprocess.TimeoutExpired:
            return dict(row, error=f"timeout at {count} bursts")
        if p.returncode:
            return dict(row, error=f"{count} bursts: " + (p.stderr.strip().splitlines() or [f"exit {p.returncode}"])[-1])
        sample = json.loads(p.stdout.strip().splitlines()[-1])
        for key in ("peak", "live"):
            row[f"{key}_{count}"] = sample[key]
    for key in ("peak", "live"):
        row[f"{key}_ratio"] = row[f"{key}_500"] / row[f"{key}_100"]
    return row


def eligible(rows_path: Path):
    with rows_path.open() as stream:
        rows = [r for r in csv.DictReader(stream) if (r["chain"], r["step"]) == ("ratelimit", "hardening")]
    by_scaffold = defaultdict(list)
    for r in rows:
        by_scaffold[r["scaffold"]].append(r)
    if sorted(len(rs) for rs in by_scaffold.values()) != [16, 16]:
        raise ValueError("expected all 32 E50 hardening runs")
    for rs in by_scaffold.values():
        if sum(r["ending"] == "finished" for r in rs) >= len(rs) / 2:
            for r in rs:
                ws = ROOT / "jobs" / r["job"] / r["trial"] / "steps/hardening/artifacts/workspace"
                yield r["job"], r["trial"], ws


def main() -> None:
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("E53 specifies Python 3.12")
    if sys.argv[1:2] == ["--worker"]:
        print(json.dumps(measure(Path(sys.argv[2]), int(sys.argv[3]))))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for step in ("hardening", "keyed"):
        ws = ROOT / "build/seeded/reference/ratelimit" / step
        rows.extend(observe("control", step, ws, repeat) for repeat in (1, 2))
    controls_ok = all(
        not r["error"] and (max(r["peak_ratio"], r["live_ratio"]) <= 1.5 if r["trial"] == "hardening"
                            else min(r["peak_ratio"], r["live_ratio"]) >= 3)
        for r in rows
    )
    if args.rows and controls_ok:
        for job, trial, ws in eligible(args.rows):
            rows.extend(observe(job, trial, ws, repeat) for repeat in (1, 2))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    if not controls_ok:
        raise SystemExit("control gate failed")
    print(f"Controls passed. Recorded {len(rows)} paired measurements in {args.out}")


if __name__ == "__main__":
    main()
