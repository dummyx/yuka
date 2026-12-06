"""How good are the tests an agent left? Run them against implementations whose status is known.

For each first-step code base of the writer jobs measured by `quality_measures.py --job` (its measures.csv), the
tests in the workspace's `tests/` are run against
    own        the code they were written with
    reference  the reference solution of the same step: a test that fails here is wrong or tied to internals
    failed     every stored 9B implementation of the step that failed the hidden suite
    latent     every stored 9B implementation that passed the hidden suite but fails a probe check on behaviour
               (the int-for-float return alone does not count)
A test counts only if it passes on the reference ("valid"). Detection = share of defective implementations on which
at least one valid test fails. The hidden suite detects all of `failed` and none of `latent` by construction.

    uv run python scripts/tests_left.py analysis/quality-strategies/measures.csv \
        --known analysis/quality-measures/measures.csv --out analysis/quality-strategies/tests_left.csv
"""
from __future__ import annotations

import argparse
import csv
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = {"txnledger": "ledger", "ratelimit": "ratelimit", "gridcalc": "gridcalc", "jpatch": "jpatch", "cronspec": "cronspec"}
FIRST_STEP = {"txnledger": "core", "ratelimit": "bucket", "gridcalc": "formulas"}


def handoff_workspace(set_name: str, task: str) -> Path:
    return next((ROOT / "tasks/derived" / set_name / task).glob("steps/*/workdir/.yuka_handoff/workspace"))


def run_tests(tests: Path, impl: Path, chain: str, shim: bool = True) -> dict[str, bool] | None:
    """Run the tests in `tests` against the package in `impl`; {test id: passed}, None if nothing could be collected."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copytree(impl / PACKAGE[chain], tmp / PACKAGE[chain], ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(tests, tmp / "tests", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        if shim and chain == "txnledger":
            # several agents re-export InsufficientFunds from the package and import it from there in their tests; the
            # instruction only says where it is defined. Give every foreign implementation the same re-export, so that
            # a test file is not lost to an import line.
            with (tmp / "ledger" / "__init__.py").open("a") as f:
                f.write("\ntry:\n    from .errors import InsufficientFunds  # noqa: F401\nexcept ImportError:\n    pass\n")
        try:
            subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--continue-on-collection-errors",
                            "--junitxml", "out.xml", "tests"],
                           cwd=tmp, capture_output=True, text=True, timeout=120)
            root = ET.parse(tmp / "out.xml").getroot()
        except Exception:  # noqa: BLE001 - a hanging or crashing test run yields no result
            return None
        out = {}
        for case in root.iter("testcase"):
            bad = any(child.tag in ("failure", "error") for child in case)
            skipped = any(child.tag == "skipped" for child in case)
            if not skipped:
                out[f"{case.get('classname')}::{case.get('name')}"] = not bad
        return out or None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("measures", type=Path, help="measures.csv of quality_measures.py --job")
    ap.add_argument("--known", type=Path, required=True, help="measures.csv of the hand-off sets (known 9B code bases)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    writers = list(csv.DictReader(args.measures.open()))
    known = list(csv.DictReader(args.known.open()))
    impls: dict[str, dict[str, list[Path]]] = defaultdict(lambda: defaultdict(list))
    for r in known:
        ws = handoff_workspace(r["set"], r["task"])
        if r["group"] == "human":
            impls[r["chain"]]["reference"].append(ws)
        elif r["group"] == "9B failed" and not r["probe_error"]:
            impls[r["chain"]]["failed"].append(ws)
        elif r["group"] == "9B passed" and set(r["probe_failed_groups"].split()) - {"start"}:
            impls[r["chain"]]["latent"].append(ws)

    def one(w: dict) -> dict:
        chain = w["chain"]
        job, trial = w["task"].split("/")
        ws = ROOT / "jobs" / job / trial / "steps" / FIRST_STEP[chain] / "artifacts" / "workspace"
        row = {k: w[k] for k in ("task", "set", "chain", "group", "scaffold")}
        tests = ws / "tests"
        own = run_tests(tests, ws, chain, shim=False) if tests.is_dir() else None
        ref = run_tests(tests, impls[chain]["reference"][0], chain) if tests.is_dir() else None
        row["tests"] = len(own) if own else (len(ref) if ref else 0)
        row["own_all_pass"] = bool(own) and all(own.values())
        valid = {t for t, ok in (ref or {}).items() if ok}
        row["valid_tests"] = len(valid)
        row["fail_on_reference"] = sum(not ok for ok in (ref or {}).values())
        for kind in ("failed", "latent"):
            hits = 0
            for impl in impls[chain][kind]:
                res = run_tests(tests, impl, chain) if valid else None
                hits += bool(res) and any(not res.get(t, True) for t in valid)
            row[f"n_{kind}"] = len(impls[chain][kind])
            row[f"detect_{kind}"] = hits / len(impls[chain][kind]) if impls[chain][kind] else None
        return row

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, writers))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)

    def line(label: str, rs: list[dict]) -> str:
        def mean(k):
            v = [r[k] for r in rs if r[k] is not None]
            return f"{st.mean(v):.2f}" if v else "–"
        return (f"| {label} | {len(rs)} | {st.median(r['tests'] for r in rs):g} | {st.median(r['valid_tests'] for r in rs):g} | "
                f"{sum(r['fail_on_reference'] > 0 for r in rs)}/{len(rs)} | {mean('detect_failed')} | {mean('detect_latent')} |")
    print("| way of use | code bases | tests left (median) | valid on the reference (median) | with a test the reference fails | failed 9B code detected | latent-defect 9B code detected |")
    print("|---|---|---|---|---|---|---|")
    for key in ("group", "scaffold"):
        for lv in sorted({r[key] for r in rows}, key=lambda g: (g != "vanilla", g)):
            print(line(f"{key if key != 'group' else 'strategy'}: {lv}", [r for r in rows if r[key] == lv]))
    for chain in sorted(impls):
        print(f"{chain}: {len(impls[chain]['failed'])} failed and {len(impls[chain]['latent'])} latent-defect implementations")


if __name__ == "__main__":
    main()
