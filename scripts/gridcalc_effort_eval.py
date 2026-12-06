"""Reasoning effort on the first gridcalc step: read the run of configs/experiments/prg-gridcalc-first-effort-r1.yaml
(and -r2) as stated there (written 2026-11-23, before the run).

Per run: `missed`, the behaviours of `formulas` (14 probe groups) the code misses, all 14 if the probe cannot import
it. Tested: (1) xhigh misses fewer than medium, (2) low misses more than medium; effort labels permuted within
strategy, two-sided, 0.05, Holm over the two. Everything else (tests left, hidden pass, tokens, endings) is
description. The effort is the agent label's suffix (t2low / t2medium / t2xhigh).

    uv run python scripts/probe_steps.py jobs/prg-gridcalc-first-effort-r* --out analysis/prg-gridcalc-first/probes_effort.csv
    uv run python scripts/gridcalc_effort_eval.py analysis/prg-gridcalc-first/probes_effort.csv \
        --experiment prg-gridcalc-first-effort-r1 prg-gridcalc-first-effort-r2 --out analysis/prg-gridcalc-first/report_effort.md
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
N_BEHAVIOURS = 14
EFFORTS = ("low", "medium", "xhigh")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


strategies = _load("gridcalc_strategies", ROOT / "scripts/gridcalc_strategies.py")
quality = strategies.quality


DRY_RUN = {"mswea": "low", "terminus2": "medium"}   # --dry-run: the two scaffolds stand in for two efforts


def effort_of(scaffold: str, dry_run: bool) -> str | None:
    if dry_run:
        return DRY_RUN.get(scaffold)
    return next((e for e in EFFORTS if scaffold == f"t2{e}"), None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path)
    ap.add_argument("--experiment", required=True, nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true",
                    help="check the analysis on a run without efforts: mini-swe-agent rows read as low, Terminus-2 rows as medium")
    args = ap.parse_args()
    probes = [r for r in csv.DictReader(args.probes.open())
              if r["experiment"] in args.experiment and not r["writer"] and r["step"] == STEP]
    mutants = strategies.defect_mutants()

    def one(r: dict) -> dict | None:
        effort = effort_of(r["scaffold"], args.dry_run)
        if effort is None:
            return None
        ws = ROOT / "jobs" / r["job"] / r["trial"] / "steps" / STEP / "artifacts" / "workspace"
        valid, share = strategies.tests_outcome(ws, mutants)
        missed = N_BEHAVIOURS if r["probe_error"] else len(
            {"/".join(c.split("/")[:2]) for c in quality.failed(r) if quality.kind(c) == "behaviour"})
        res = json.loads((ROOT / "jobs" / r["job"] / r["trial"] / "result.json").read_text())
        s = res["step_results"][0]
        return {"job": r["job"], "trial": r["trial"], "experiment": r["experiment"], "effort": effort, "strategy": r["strategy"],
                "importable": not r["probe_error"], "hidden_pass": float(r["hidden_reward"] or 0) >= 1, "missed": missed,
                "valid_tests": valid, "tests": share,
                "tokens": (s.get("agent_result") or {}).get("n_output_tokens") or 0,
                "ending": (s.get("exception_info") or {}).get("exception_type") or "normal"}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for r in pool.map(one, probes) if r]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    out = [f"# gridcalc first step, reasoning effort: {' + '.join(args.experiment)}", "",
           f"{len(rows)} runs; behaviours of `formulas` ({N_BEHAVIOURS} groups, all of them for code that cannot be imported); "
           f"{len(mutants)} defect mutants.", "",
           "| effort | strategy | runs | pass hidden | importable | behaviours missed, mean (sd) | mutants their tests detect, mean | tests valid on the reference, median | output tokens, median (k) | endings |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for e in EFFORTS:
        for g in [*sorted({r["strategy"] for r in rows}), "both"]:
            rs = [r for r in rows if r["effort"] == e and (g == "both" or r["strategy"] == g)]
            if not rs:
                continue
            ends: dict[str, int] = {}
            for r in rs:
                ends[r["ending"]] = ends.get(r["ending"], 0) + 1
            sd = f"{st.stdev(r['missed'] for r in rs):.2f}" if len(rs) > 1 else "–"
            out.append(f"| {e} | {g} | {len(rs)} | {sum(r['hidden_pass'] for r in rs)}/{len(rs)} | {sum(r['importable'] for r in rs)}/{len(rs)} | "
                       f"{st.mean(r['missed'] for r in rs):.2f} ({sd}) | {st.mean(r['tests'] for r in rs):.2f} | "
                       f"{st.median(r['valid_tests'] for r in rs):g} | {st.median(r['tokens'] for r in rs) / 1000:.0f} | "
                       + ", ".join(f"{k} {v}" for k, v in sorted(ends.items())) + " |")
    # strategies.permutation permutes `strategy` within `scaffold`: give it effort as the label, strategy as the stratum
    perm_rows = [{"strategy": r["effort"], "scaffold": r["strategy"], "missed": r["missed"]} for r in rows]
    tests = [("1. xhigh runs miss fewer behaviours than medium runs", "xhigh", -1),
             ("2. low runs miss more behaviours than medium runs", "low", +1)]
    res = []
    for label, e, sign in tests:
        if {e, "medium"} <= {r["effort"] for r in rows}:
            res.append((label, e, sign, *strategies.permutation(perm_rows, "missed", e, "medium")))
    order = sorted(range(len(res)), key=lambda i: res[i][4])
    holm: dict[int, bool] = {}
    for rank, i in enumerate(order):
        holm[i] = res[i][4] <= 0.05 / (len(res) - rank) and all(holm[j] for j in order[:rank])
    out += ["", "## Tested (effort labels permuted within strategy)", "",
            "| statement | difference | p | Holm at 0.05 |", "|---|---|---|---|"]
    for i, (label, e, sign, diff, p) in enumerate(res):
        out.append(f"| {label} | {e} − medium {diff:+.2f} | {p:.4f} | {'holds' if holm[i] and diff * sign > 0 else ('opposite' if holm[i] else 'not shown')} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
