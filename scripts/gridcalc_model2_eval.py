"""Second model on the first gridcalc step: read the pass of configs/experiments/tsubame-model2-gridcalc-first.yaml as
stated there (written 2026-11-21, before submission).

Two outcomes per run, on every run whether or not its hidden suite passed:

    missed  behaviours (groups of probe checks of kind "behaviour", scripts/gridcalc_quality.py) the code misses after
            `formulas`; code the probe cannot import misses all 14 of them
    tests   share of the 19 defect mutants of the reference at `formulas` on which a test of the run fails that passes
            on the reference (0 for a run that left no such test), as in scripts/gridcalc_strategies.py

Tested (two-sided, 0.05, Holm over the two):
    1. the second model's code misses more behaviours than Qwen3.8-27B's (the first steps of the two TSUBAME strategy
       samples, tsubame-strat-budget-gridcalc and -gridcalc2: same task step, scaffolds, strategies and budgets);
       model labels permuted within scaffold x strategy, statistic the difference of the two models' means
    2. within the second model, tdd's tests detect more mutants than vanilla's; strategy labels permuted within
       scaffold
Everything else is description: both models by strategy, the strategy effects of each model side by side.

    uv run python scripts/gridcalc_model2_eval.py analysis/quality-steps-gridcalc/probes.csv \
        --model2 tsubame-model2-gridcalc-first --out analysis/quality-steps-gridcalc/model2.md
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
N_BEHAVIOURS = 14   # behaviour groups the probe has at `formulas` (counted on the reference, 2026-11-21)
BASE = ("tsubame-strat-budget-gridcalc", "tsubame-strat-budget-gridcalc2")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


strategies = _load("gridcalc_strategies", ROOT / "scripts/gridcalc_strategies.py")
quality = strategies.quality


def permutation(rows: list[dict], key: str, label: str, a: str, b: str, strata: tuple[str, ...],
                n: int = 20000, seed: int = 20261121) -> tuple[float, float]:
    """Difference of means a - b of `key` between the values a and b of `label`, labels permuted within strata."""
    rs = [r for r in rows if r[label] in (a, b)]

    def diff(labels) -> float:
        return (st.mean(r[key] for r, g in zip(rs, labels, strict=True) if g == a)
                - st.mean(r[key] for r, g in zip(rs, labels, strict=True) if g == b))
    obs = diff([r[label] for r in rs])
    groups: dict[tuple, list[int]] = {}
    for i, r in enumerate(rs):
        groups.setdefault(tuple(r[s] for s in strata), []).append(i)
    rng, hits = random.Random(seed), 0
    for _ in range(n):
        labels = [None] * len(rs)
        for idx in groups.values():
            perm = [rs[i][label] for i in idx]
            rng.shuffle(perm)
            for i, g in zip(idx, perm, strict=True):
                labels[i] = g
        hits += abs(diff(labels)) >= abs(obs) - 1e-12
    return obs, (hits + 1) / (n + 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path, nargs="+")
    ap.add_argument("--model2", required=True, nargs="+", help="experiment name(s) of the second model's runs")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    wanted = set(BASE) | set(args.model2)
    probes = [r for p in args.probes for r in csv.DictReader(p.open())
              if r["experiment"] in wanted and not r["writer"] and r["step"] == STEP]
    mutants = strategies.defect_mutants()

    def one(r: dict) -> dict:
        ws = ROOT / "jobs" / r["job"] / r["trial"] / "steps" / STEP / "artifacts" / "workspace"
        valid, share = strategies.tests_outcome(ws, mutants)
        missed = N_BEHAVIOURS if r["probe_error"] else len({"/".join(c.split("/")[:2]) for c in quality.failed(r) if quality.kind(c) == "behaviour"})
        res = json.loads((ROOT / "jobs" / r["job"] / r["trial"] / "result.json").read_text())
        s = res["step_results"][0]
        return {"job": r["job"], "trial": r["trial"], "experiment": r["experiment"], "arm": "model2" if r["experiment"] in args.model2 else "27B",
                "model": r["model"], "scaffold": r["scaffold"], "strategy": r["strategy"], "importable": not r["probe_error"],
                "hidden_pass": float(r["hidden_reward"] or 0) >= 1, "missed": missed, "valid_tests": valid, "tests": share,
                "tokens": (s.get("agent_result") or {}).get("n_output_tokens") or 0,
                "ending": (s.get("exception_info") or {}).get("exception_type") or "normal"}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, probes))
    # "Every run counts": a run that left no workspace at the step (the trial ended before the code was saved) has no
    # row in the probe table. It counts as code that cannot be imported, with no test of its own.
    seen = {(r["job"], r["trial"]) for r in rows}
    for exp in sorted(wanted):
        for p in sorted((ROOT / "jobs").glob(f"{exp}__*/gridcalc__*/result.json")):
            job, trial = p.parent.parent.name, p.parent.name
            if (job, trial) in seen:
                continue
            _, scaffold, model, strategy = job.split("__")
            s = json.loads(p.read_text())["step_results"][0]
            rows.append({"job": job, "trial": trial, "experiment": exp, "arm": "model2" if exp in args.model2 else "27B",
                         "model": model, "scaffold": scaffold, "strategy": strategy, "importable": False, "hidden_pass": False,
                         "missed": N_BEHAVIOURS, "valid_tests": 0, "tests": 0.0,
                         "tokens": (s.get("agent_result") or {}).get("n_output_tokens") or 0,
                         "ending": (s.get("exception_info") or {}).get("exception_type") or "normal"})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    models = {arm: sorted({r["model"] for r in rows if r["arm"] == arm}) for arm in ("27B", "model2")}
    out = [f"# gridcalc first step, second model against Qwen3.8-27B: {' + '.join(args.model2)}", "",
           f"Arms: 27B = {', '.join(models['27B'])} ({sum(r['arm'] == '27B' for r in rows)} runs of {', '.join(BASE)}); "
           f"model2 = {', '.join(models['model2'])} ({sum(r['arm'] == 'model2' for r in rows)} runs). {len(mutants)} defect mutants; "
           f"code that cannot be imported counts as missing all {N_BEHAVIOURS} behaviours.", "",
           "| arm | strategy | runs | pass hidden | importable | behaviours missed, mean | mutants their tests detect, mean | tests valid, median | output tokens, median (k) | endings |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    order = sorted({r["strategy"] for r in rows}, key=lambda g: (g != "vanilla", g))
    for arm in ("27B", "model2"):
        for g in [*order, "all"]:
            rs = [r for r in rows if r["arm"] == arm and (g == "all" or r["strategy"] == g)]
            if not rs:
                continue
            ends: dict[str, int] = {}
            for r in rs:
                ends[r["ending"]] = ends.get(r["ending"], 0) + 1
            out.append(f"| {arm} | {g} | {len(rs)} | {sum(r['hidden_pass'] for r in rs)}/{len(rs)} | {sum(r['importable'] for r in rs)}/{len(rs)} | "
                       f"{st.mean(r['missed'] for r in rs):.2f} | {st.mean(r['tests'] for r in rs):.2f} | {st.median(r['valid_tests'] for r in rs):g} | "
                       f"{st.median(r['tokens'] for r in rs) / 1000:.0f} | " + ", ".join(f"{k} {v}" for k, v in sorted(ends.items())) + " |")

    m2 = [r for r in rows if r["arm"] == "model2"]
    tests = [("1. the second model's code misses more behaviours than the 27B's", *permutation(rows, "missed", "arm", "model2", "27B", ("scaffold", "strategy"))),
             ("2. within the second model, tdd's tests detect more mutants than vanilla's", *permutation(m2, "tests", "strategy", "tdd", "vanilla", ("scaffold",)))]
    order_p = sorted(range(len(tests)), key=lambda i: tests[i][2])
    holm: dict[int, bool] = {}
    for rank, i in enumerate(order_p):
        holm[i] = tests[i][2] <= 0.05 / (len(tests) - rank) and all(holm[j] for j in order_p[:rank])
    out += ["", "## Tested", "", "| statement | difference of means | p | Holm at 0.05 |", "|---|---|---|---|"]
    for i, (label, diff, p) in enumerate(tests):
        out.append(f"| {label} | {diff:+.3f} | {p:.4f} | {'holds' if holm[i] and diff > 0 else ('opposite' if holm[i] else 'not shown')} |")

    out += ["", "## Strategy effects per model (description, not tested)", "",
            "| strategy − vanilla | 27B: behaviours missed | model2: behaviours missed | 27B: mutants detected | model2: mutants detected |", "|---|---|---|---|---|"]
    for g in order:
        if g == "vanilla":
            continue
        cells = []
        for key in ("missed", "tests"):
            for arm in ("27B", "model2"):
                rs = [r for r in rows if r["arm"] == arm]
                if any(r["strategy"] == g for r in rs) and any(r["strategy"] == "vanilla" for r in rs):
                    d, p = permutation(rs, key, "strategy", g, "vanilla", ("scaffold",), n=5000)
                    cells.append(f"{d:+.2f} (p {p:.2f})")
                else:
                    cells.append("–")
        out.append(f"| {g} | {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
