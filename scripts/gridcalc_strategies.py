"""Ways of use compared on gridcalc by what their code misses and by the tests they leave, on every run.

Written on 2026-11-18 before the pass `tsubame-strat-budget-gridcalc2` was submitted; its header states what is
tested. Three outcomes per run, on every run whether or not its hidden suites passed (no selection on the outcome):

    missed      number of behaviours (groups of probe checks, kind "behaviour" of gridcalc_quality.py) the code misses
                after `formulas`, the one step every run does on the same footing
    tests       share of the defect mutants of the reference at `formulas` (the survivors of the hidden suite that
                scripts/seeded/equivalent.json does not list) on which a test of the run fails that passes on the
                reference; 0 for a run that left no such test
    missed_end  behaviours missed by the code after `restructure`, the end of the chain: what the way of use
                delivers after three requests under the step budgets (a step that ran out of budget counts as it is)

Tested (two-sided, 0.05, Holm over the three): maintainer against vanilla on `missed`, tdd against vanilla on
`tests`, maintainer against vanilla on `missed_end`. The test permutes the strategy labels of the runs within each
scaffold; the statistic is the difference of the two strategies' means. Everything else in the output is description.

    uv run python scripts/gridcalc_strategies.py analysis/quality-steps-gridcalc/probes.csv \
        --experiment tsubame-strat-budget-gridcalc2 --out analysis/quality-steps-gridcalc/strategies2.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import random
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEP = "formulas"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


quality = _load("gridcalc_quality", ROOT / "scripts/gridcalc_quality.py")
tests_left = _load("tests_left", ROOT / "scripts/tests_left.py")


def defect_mutants() -> list[Path]:
    reading = json.loads((ROOT / "scripts/seeded/equivalent.json").read_text())
    rows = csv.DictReader((ROOT / "analysis/seeded/mutants_gridcalc.csv").open())
    ids = [r["id"] for r in rows if r["step"] == STEP and r["hidden_pass"] == "True" and f"gridcalc/{STEP}/{r['id']}" not in reading]
    return [ROOT / "build/seeded/mutants/gridcalc" / STEP / i for i in ids]


def tests_outcome(workspace: Path, mutants: list[Path]) -> tuple[int, float]:
    """(tests that pass on the reference, share of the mutants on which one of them fails)."""
    tests = workspace / "tests"
    ref = tests_left.run_tests(tests, ROOT / "build/seeded/reference/gridcalc" / STEP, "gridcalc") if tests.is_dir() else None
    valid = {t for t, ok in (ref or {}).items() if ok}
    if not valid:
        return 0, 0.0
    hits = 0
    for m in mutants:
        res = tests_left.run_tests(tests, m, "gridcalc")
        hits += bool(res) and any(not res.get(t, True) for t in valid)
    return len(valid), hits / len(mutants)


def permutation(rows: list[dict], key: str, a: str, b: str, n: int = 20000, seed: int = 20261118) -> tuple[float, float]:
    """Difference of means a - b and its two-sided p, strategy labels permuted within scaffold."""
    rs = [r for r in rows if r["strategy"] in (a, b) and r[key] is not None]

    def diff(labels) -> float:
        xa = [r[key] for r, g in zip(rs, labels, strict=True) if g == a]
        xb = [r[key] for r, g in zip(rs, labels, strict=True) if g == b]
        return st.mean(xa) - st.mean(xb)
    obs = diff([r["strategy"] for r in rs])
    rng = random.Random(seed)
    by_scaffold: dict[str, list[int]] = {}
    for i, r in enumerate(rs):
        by_scaffold.setdefault(r["scaffold"], []).append(i)
    hits = 0
    for _ in range(n):
        labels = [None] * len(rs)
        for idx in by_scaffold.values():
            perm = [rs[i]["strategy"] for i in idx]
            rng.shuffle(perm)
            for i, g in zip(idx, perm, strict=True):
                labels[i] = g
        hits += abs(diff(labels)) >= abs(obs) - 1e-12
    return obs, (hits + 1) / (n + 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path)
    ap.add_argument("--experiment", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    every = [r for r in csv.DictReader(args.probes.open()) if r["experiment"] == args.experiment and not r["writer"]]
    probes = [r for r in every if r["step"] == STEP]
    end = {(r["job"], r["trial"]): r for r in every if r["step"] == "restructure" and not r["probe_error"]}
    mutants = defect_mutants()

    def one(r: dict) -> dict:
        ws = ROOT / "jobs" / r["job"] / r["trial"] / "steps" / STEP / "artifacts" / "workspace"
        valid, share = tests_outcome(ws, mutants)
        def behaviours_of(row) -> set[str]:
            return {"/".join(c.split("/")[:2]) for c in quality.failed(row) if quality.kind(c) == "behaviour"}
        behaviours = behaviours_of(r)
        last = end.get((r["job"], r["trial"]))
        return {"missed_end": len(behaviours_of(last)) if last else None, "job": r["job"], "trial": r["trial"], "scaffold": r["scaffold"], "strategy": r["strategy"], "probe_error": r["probe_error"],
                "hidden_pass": float(r["hidden_reward"] or 0) >= 1, "missed": len(behaviours), "valid_tests": valid, "tests": share}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, probes))
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    broken = [r for r in rows if r["probe_error"]]
    rows = [r for r in rows if not r["probe_error"]]

    strategies = sorted({r["strategy"] for r in rows}, key=lambda g: (g != "vanilla", g))

    def ends(rs) -> str:
        v = sorted(r["missed_end"] for r in rs if r["missed_end"] is not None)
        return f"{st.mean(v):.2f} ({' '.join(map(str, v))})" if v else "–"
    out = [f"# gridcalc, ways of use after `{STEP}`: {args.experiment}", "",
           f"{len(rows)} runs ({len(broken)} more left code that cannot be imported and are not in the tables); {len(mutants)} defect mutants.", "",
           "| strategy | scaffold | runs | pass hidden | behaviours missed, mean (values) | runs missing none | tests valid on the reference, median | mutants their tests detect, mean | behaviours missed at the end of the chain, mean (values) |",
           "|---|---|---|---|---|---|---|---|---|"]
    for g in strategies:
        for sc in [*sorted({r["scaffold"] for r in rows}), "both"]:
            rs = [r for r in rows if r["strategy"] == g and (sc == "both" or r["scaffold"] == sc)]
            if rs:
                out.append(f"| {g} | {sc} | {len(rs)} | {sum(r['hidden_pass'] for r in rs)}/{len(rs)} | {st.mean(r['missed'] for r in rs):.2f} "
                           f"({' '.join(str(v) for v in sorted(r['missed'] for r in rs))}) | {sum(r['missed'] == 0 for r in rs)}/{len(rs)} | "
                           f"{st.median(r['valid_tests'] for r in rs):g} | {st.mean(r['tests'] for r in rs):.2f} | " + ends(rs) + " |")
    out += ["", "## Tested", "", "| statement | difference of means | p (permutation within scaffold) | Holm at 0.05 |", "|---|---|---|---|"]
    tests = [("maintainer misses more behaviours than vanilla", "missed", "maintainer", "vanilla"),
             ("tdd's tests detect more mutants than vanilla's", "tests", "tdd", "vanilla"),
             ("at the end of the chain maintainer misses more behaviours than vanilla", "missed_end", "maintainer", "vanilla")]
    res = [(label, *permutation(rows, key, a, b)) for label, key, a, b in tests]
    order = sorted(range(len(res)), key=lambda i: res[i][2])
    holm = {}
    for rank, i in enumerate(order):
        holm[i] = res[i][2] <= 0.05 / (len(res) - rank) and all(holm.get(j, True) for j in order[:rank])
    for i, (label, diff, p) in enumerate(res):
        out.append(f"| {label} | {diff:+.2f} | {p:.4f} | {'holds' if holm[i] and diff > 0 else 'not shown'} |")
    out += ["", "## Every pair (description, not tested)", "",
            "| a | b | behaviours missed, a − b | p | mutants detected, a − b | p | missed at the end, a − b | p |", "|---|---|---|---|---|---|---|---|"]
    for i, a in enumerate(strategies):
        for b in strategies[i + 1:]:
            d1, p1 = permutation(rows, "missed", a, b)
            d2, p2 = permutation(rows, "tests", a, b)
            d3, p3 = permutation(rows, "missed_end", a, b)
            out.append(f"| {a} | {b} | {d1:+.2f} | {p1:.3f} | {d2:+.2f} | {p2:.3f} | {d3:+.2f} | {p3:.3f} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
