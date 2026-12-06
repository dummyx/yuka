"""tdd against vanilla on the first gridcalc step: read the run of configs/experiments/prg-gridcalc-first-r1.yaml (and -r2) as stated
there (written 2026-11-20, before the run).

Per run (every run, whether or not its hidden suite passed): `tests`, the share of the 19 defect mutants of the
reference at `formulas` on which a test of the run fails that passes on the reference (0 for a run that left no
such test), as in scripts/gridcalc_strategies.py. Tested: tdd against vanilla on `tests`, difference of means,
strategy labels permuted within scaffold, two-sided, 0.05. Everything else is description.

    uv run python scripts/probe_steps.py jobs/prg-gridcalc-first-r* --out analysis/prg-gridcalc-first/probes.csv
    uv run python scripts/gridcalc_first_eval.py analysis/prg-gridcalc-first/probes.csv --experiment prg-gridcalc-first-r1 prg-gridcalc-first-r2 \
        --out analysis/prg-gridcalc-first/report.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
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


strategies = _load("gridcalc_strategies", ROOT / "scripts/gridcalc_strategies.py")
quality = strategies.quality


def ending(job: str, trial: str) -> str:
    try:
        r = json.loads((ROOT / "jobs" / job / trial / "result.json").read_text())
        s = r["step_results"][0]
        return (s.get("exception_info") or {}).get("exception_type") or "normal"
    except Exception:  # noqa: BLE001
        return "?"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path)
    ap.add_argument("--experiment", required=True, nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--against", nargs="+", default=["tdd"],
                    help="strategies each tested against vanilla on `tests` (Holm over them; default: tdd alone)")
    args = ap.parse_args()
    arms = ["vanilla", *args.against]
    probes = [r for r in csv.DictReader(args.probes.open())
              if r["experiment"] in args.experiment and not r["writer"] and r["step"] == STEP and r["strategy"] in arms]
    mutants = strategies.defect_mutants()

    def one(r: dict) -> dict:
        ws = ROOT / "jobs" / r["job"] / r["trial"] / "steps" / STEP / "artifacts" / "workspace"
        valid, share = strategies.tests_outcome(ws, mutants)
        behaviours = {"/".join(c.split("/")[:2]) for c in quality.failed(r) if quality.kind(c) == "behaviour"}
        res = json.loads((ROOT / "jobs" / r["job"] / r["trial"] / "result.json").read_text())
        tokens = (res["step_results"][0].get("agent_result") or {}).get("n_output_tokens") or 0
        return {"job": r["job"], "trial": r["trial"], "experiment": r["experiment"], "scaffold": r["scaffold"], "strategy": r["strategy"],
                "probe_error": r["probe_error"], "hidden_pass": float(r["hidden_reward"] or 0) >= 1, "missed": len(behaviours),
                "valid_tests": valid, "tests": share, "tokens": tokens, "ending": ending(r["job"], r["trial"])}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, probes))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def sd(v) -> str:
        return f"{st.stdev(v):.2f}" if len(v) > 1 else "–"
    out = [f"# gridcalc first step, {', '.join(args.against)} against vanilla: {' + '.join(args.experiment)}", "",
           f"{len(rows)} runs; {len(mutants)} defect mutants. Runs whose code cannot be imported keep their tests outcome "
           "(it does not need the probe) and have no behaviours count.", "",
           "| strategy | scaffold | runs | pass hidden | mutants their tests detect, mean (sd) | among runs with a valid test | runs with a valid test | tests valid on the reference, median | behaviours missed, mean | output tokens, median (k) | endings |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in arms:
        for sc in [*sorted({r["scaffold"] for r in rows}), "both"]:
            rs = [r for r in rows if r["strategy"] == g and (sc == "both" or r["scaffold"] == sc)]
            if not rs:
                continue
            with_tests = [r["tests"] for r in rs if r["valid_tests"]]
            probed = [r["missed"] for r in rs if not r["probe_error"]]
            ends = {}
            for r in rs:
                ends[r["ending"]] = ends.get(r["ending"], 0) + 1
            out.append(f"| {g} | {sc} | {len(rs)} | {sum(r['hidden_pass'] for r in rs)}/{len(rs)} | {st.mean(r['tests'] for r in rs):.2f} ({sd([r['tests'] for r in rs])}) | "
                       f"{st.mean(with_tests):.2f} | {len(with_tests)}/{len(rs)} | {st.median(r['valid_tests'] for r in rs):g} | "
                       f"{st.mean(probed):.2f} | {st.median(r['tokens'] for r in rs) / 1000:.0f} | "
                       + ", ".join(f"{k} {v}" for k, v in sorted(ends.items())) + " |" if probed and with_tests else
                       f"| {g} | {sc} | {len(rs)} | {sum(r['hidden_pass'] for r in rs)}/{len(rs)} | {st.mean(r['tests'] for r in rs):.2f} | – | {len(with_tests)}/{len(rs)} | – | – | – | – |")
    res = [(g, *strategies.permutation(rows, "tests", g, "vanilla")) for g in args.against]
    order = sorted(range(len(res)), key=lambda i: res[i][2])
    holm: dict[int, bool] = {}
    for rank, i in enumerate(order):
        holm[i] = res[i][2] <= 0.05 / (len(res) - rank) and all(holm[j] for j in order[:rank])
    out += ["", "## Tested", "", f"| statement | difference | p (permutation within scaffold) | {'Holm ' if len(res) > 1 else ''}at 0.05 |", "|---|---|---|---|"]
    for i, (g, diff, p) in enumerate(res):
        out.append(f"| the tests a {g} run leaves detect more defect mutants than a vanilla run's | {g} − vanilla {diff:+.3f} | {p:.4f} | "
                   f"{'holds' if holm[i] and diff > 0 else ('opposite' if holm[i] else 'not shown')} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
