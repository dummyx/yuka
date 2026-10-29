#!/usr/bin/env python3
"""Yuka chain verifier.

Runs the hidden suite of the current step plus every earlier step's suite (regression)
and writes a multi-dimensional reward to /logs/verifier/reward.json:

  reward               1 if the current suite and all earlier suites fully pass, else 0
  step_pass            1 if the current suite fully passes
  step_pass_frac       fraction of current-suite tests passing
  regression_pass_frac mean fraction of earlier-suite tests passing (1.0 when no earlier step)
  tests_total/passed   totals over all suites run

Per-suite junit XML and pytest logs are left next to the reward for later analysis.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "suites.json").read_text())
SUITE_ORDER: list[str] = CONFIG["order"]


def run_suite(name: str, workdir: Path, out_dir: Path) -> dict:
    xml_path = out_dir / f"junit-{name}.xml"
    cmd = [
        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--junitxml={xml_path}", str(HERE / "suites" / name),
    ]
    env = {**os.environ, "PYTHONPATH": str(workdir), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=900, env=env)
        output, rc = proc.stdout + proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        output, rc = f"TIMEOUT: {exc}", 124
    (out_dir / f"pytest-{name}.log").write_text(output)
    passed = failed = errors = skipped = 0
    if xml_path.exists():
        for ts in ET.parse(xml_path).getroot().iter("testsuite"):
            t = int(ts.get("tests", 0)); f = int(ts.get("failures", 0))
            e = int(ts.get("errors", 0)); s = int(ts.get("skipped", 0))
            failed += f; errors += e; skipped += s; passed += t - f - e - s
    else:
        errors = 1  # collection crash or interpreter failure
    total = passed + failed + errors
    return {"suite": name, "passed": passed, "failed": failed, "errors": errors,
            "skipped": skipped, "total": total, "returncode": rc,
            "pass_frac": (passed / total) if total else 0.0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True, choices=SUITE_ORDER)
    ap.add_argument("--workdir", default=CONFIG.get("workdir", "/app"))
    ap.add_argument("--out", default="/logs/verifier")
    args = ap.parse_args()
    workdir, out_dir = Path(args.workdir), Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    idx = SUITE_ORDER.index(args.suite)
    current = run_suite(args.suite, workdir, out_dir)
    earlier = [run_suite(s, workdir, out_dir) for s in SUITE_ORDER[:idx]]

    step_pass = int(current["total"] > 0 and current["pass_frac"] == 1.0)
    regression_frac = (sum(e["pass_frac"] for e in earlier) / len(earlier)) if earlier else 1.0
    reward = {
        "reward": int(step_pass and regression_frac == 1.0),
        "step_pass": step_pass,
        "step_pass_frac": round(current["pass_frac"], 4),
        "regression_pass_frac": round(regression_frac, 4),
        "tests_total": current["total"] + sum(e["total"] for e in earlier),
        "tests_passed": current["passed"] + sum(e["passed"] for e in earlier),
    }
    (out_dir / "reward.json").write_text(json.dumps(reward))
    (out_dir / "suite_results.json").write_text(json.dumps({"step": args.suite, "current": current, "earlier": earlier}, indent=2))
    print(json.dumps(reward))
    return 0


if __name__ == "__main__":
    sys.exit(main())
