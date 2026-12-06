"""Benchmark v2 greenfield suite (tasks/v2-greenfield: the first step of each chain): what the stored first steps
say. No new run: the first step of a chain is the same task in every chain run made so far (no first step quotes
anything), so the chain runs already hold it for every cell. Written 2026-12-02, while E50 (the brownfield
calibration) was still running and before this script was run on anything; it is the greenfield half of that
calibration and sizes the TSUBAME run of the v2 suites. NOTHING IS TESTED, and no comparison of strategies,
scaffolds, models or hosts from it goes into a result.

The read-out is parts 1 to 3 of E50's (configs/experiments/prg-v2-brown-r1.yaml), with the same thresholds, per
source and never pooled across sources:

    1. Endings        per chain x scaffold; fewer than half ending normally -> "not calibrated"
    2. Floor/ceiling  strict pass of the first step over the calibrated scaffolds, flagged at >= 0.9 or <= 0.1
    3. Spread         per layer: mean, range of the cell means, sd within cells, ICC(1,1) over the cells
                      scaffold x strategy within chain, within-cell share of the sum of squares

Layers: those of scripts/v2_brown_readout.py without rewrite share (nothing is inherited), plus the scaling layer
of the v2 profile (docs/design.md, "Benchmark v2 architecture", 3): scripts/perf_probe.py's instruction ratio
I(5N)/I(N), the share of runs read as superlinear, and log10 of the instructions at 5N against the reference. A run
the scaling probe cannot read is left out of that layer and counted.
(Added 2026-12-02 after the first run of this script, which showed the scaling probe reading 28 of 72 gridcalc first
steps on TSUBAME: the count of unread end states was wrong, the csv turned the flag into text, and what stopped the
probe is now shown per chain: RecursionError, timeout, or another error. No other number changed.)

Sources (all read before in their own records; the unread E44 runs, tsubame-matrix-quote, are NOT used):
    prg, 27B NVFP4, 65,536-token context      prg-matrix-quote-r1..r4 (E42, E48), prg-matrix-quote-cg-r1, -r2 (E49)
    TSUBAME, 27B FP8, budgeted regime         tsubame-strat-budget (E13), -gridcalc (E17), -gridcalc2 (E34)
    TSUBAME, 35B-A3B, budgeted regime         tsubame-model2-gridcalc-first (E38; gridcalc only)

    uv run python scripts/v2_green_readout.py --out analysis/v2-green-stored/report.md
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


brown = _load("v2_brown_readout", ROOT / "scripts/v2_brown_readout.py")
perf_probe = _load("perf_probe", ROOT / "scripts/perf_probe.py")
profile = brown.profile
icc, num, cells, mean = brown.icc, brown.num, brown.cells, brown.mean

SOURCES = {
    "prg, 27B NVFP4 (65,536-token context)": ("prg-matrix-quote-r1", "prg-matrix-quote-r2", "prg-matrix-quote-r3", "prg-matrix-quote-r4",
                                               "prg-matrix-quote-cg-r1", "prg-matrix-quote-cg-r2"),
    "TSUBAME, 27B FP8 (budgeted regime)": ("tsubame-strat-budget", "tsubame-strat-budget-gridcalc", "tsubame-strat-budget-gridcalc2"),
    "TSUBAME, 35B-A3B (budgeted regime)": ("tsubame-model2-gridcalc-first",),
}
CHAINS = ("ratelimit", "txnledger", "jpatch", "cronspec", "gridcalc")
LAYERS = [(k, n, f) for k, n, f in brown.LAYERS if k != "rewrite"] + [
    ("ins_scale", "instructions, I(5N)/I(N)", "{:.1f}"), ("superlinear", "read as superlinear, share", "{:.2f}"),
    ("log10_ins_vs_ref", "log10 instructions at 5N against the reference", "{:+.2f}")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    args = ap.parse_args()
    first = {c: profile.chain_steps(c)[0] for c in CHAINS}
    ctx = {"total": {(c, s): profile.n_behaviours(c, s) for c, s in first.items()},
           "mutants": {(c, s): profile.defect_mutants(c, s) for c, s in first.items()}}
    ref = json.loads((ROOT / "analysis/q2-validity-audit/perf_reference.json").read_text())
    args.out.parent.mkdir(parents=True, exist_ok=True)

    todo = []
    for source, experiments in SOURCES.items():
        for job in sorted(p for p in args.jobs.iterdir() if p.is_dir() and p.name.split("__")[0] in experiments):
            for trial in sorted(p for p in job.iterdir() if p.is_dir() and (p / "result.json").is_file()):
                chain = trial.name.split("__")[0]
                if chain in first:
                    todo.append((source, job.name, trial, chain))
    assert todo, f"no stored first steps under {args.jobs}"

    def one(t) -> dict:
        source, job, trial, chain = t
        step = first[chain]
        row = {"source": source, "model": job.split("__")[2], **brown.run_row(job, trial, chain, step, None, ctx)}
        row.pop("rewrite")
        ws = trial / "steps" / step / "artifacts" / "workspace"
        p = {}
        if row["sloc"] is not None:
            p = perf_probe.probe_workspace(ws, chain, step, ref[f"{chain}/{step}"]["ins_5n"])
        ok = bool(p) and p["ins_scale"] is not None
        err = (p.get("perf_error") or "") if p else ""
        row.update({"perf_ok": ok if p else None,
                    "perf_stop": "" if not p or ok else "RecursionError" if "RecursionError" in err else "timeout" if err == "TIMEOUT" else "other error",
                    "ins_scale": p.get("ins_scale") if ok else None,
                    "superlinear": None if not p or p["superlinear"] is None else float(p["superlinear"]),
                    "log10_ins_vs_ref": p.get("log10_ins_vs_ref") if ok else None})
        return row
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, todo))
    brown.write_csv(args.out.with_suffix(".csv"), rows)
    rows = brown.read_csv(args.out.with_suffix(".csv"))
    for r in rows:
        r["perf_ok"] = None if r["perf_ok"] is None else r["perf_ok"] == "True"

    strategies = sorted({r["strategy"] for r in rows}, key=lambda g: (g != "vanilla", g))
    out = ["# Benchmark v2 greenfield suite: the stored first steps", "",
           "Nothing is tested. No new run: the first step of every chain run read before, per source, never pooled across "
           "sources. The read-out is parts 1 to 3 of E50's, fixed in the header of `scripts/v2_green_readout.py` before it "
           "was run. The unread runs of `tsubame-matrix-quote` (E44) are not used.", "",
           "Behaviour groups and defect mutants at the first step: "
           + "; ".join(f"{c} `{s}` {ctx['total'][c, s]} groups, {len(ctx['mutants'][c, s])} mutants" for c, s in first.items()) + ".", ""]
    for source, experiments in SOURCES.items():
        rs_all = [r for r in rows if r["source"] == source]
        if not rs_all:
            continue
        scaffolds = sorted({r["scaffold"] for r in rs_all})
        out += [f"## {source}", "",
                f"{len(rs_all)} first steps ({', '.join('`' + e + '`' for e in experiments)}). Workspaces lost by the harness: "
                f"{sum(bool(r['workspace_lost']) for r in rs_all)}. End states the behaviour probe could not read (counted as missing "
                f"every behaviour): {sum(r['probe_ok'] is False for r in rs_all)}. End states the scaling probe could not read (left "
                f"out of that layer): {sum(r['perf_ok'] is False for r in rs_all)}.", "",
                "### 1. Endings", "",
                "| chain | step | scaffold | runs | finished | budget | gave up | clock | error | finished, per strategy ("
                + ", ".join(strategies) + ") | calibrated |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        calibrated = set()
        for c in CHAINS:
            for sc in scaffolds:
                rs = [r for r in rs_all if r["chain"] == c and r["scaffold"] == sc]
                if not rs:
                    continue
                fin = sum(r["ending"] == "finished" for r in rs)
                if 2 * fin >= len(rs):
                    calibrated.add((c, sc))
                per = ", ".join(f"{sum(r['ending'] == 'finished' for r in rs if r['strategy'] == g)}/{sum(r['strategy'] == g for r in rs)}" for g in strategies)
                out.append(f"| {c} | {first[c]} | {sc} | {len(rs)} | " + " | ".join(str(sum(r["ending"] == e for r in rs)) for e in ("finished", "budget", "gave up", "clock", "error"))
                           + f" | {per} | {'yes' if (c, sc) in calibrated else '**no**'} |")
        other = sorted({r["ending"] for r in rs_all} - {"finished", "budget", "gave up", "clock", "error"})
        if other:
            out += ["", "Other endings: " + ", ".join(f"{e} {sum(r['ending'] == e for r in rs_all)}" for e in other) + "."]
        out += ["", "Scaling probe, per chain (end states with code): " + "; ".join(
            f"{c} read {sum(r['perf_ok'] is True for r in q)}/{len(q)}"
            + "".join(f", {k} {sum(r['perf_stop'] == k for r in q)}" for k in ("RecursionError", "timeout", "other error") if any(r["perf_stop"] == k for r in q))
            + (f" (of the unread, {sum(r['strict'] == 1 for r in q if r['perf_ok'] is False)} pass the hidden suite)" if any(r["perf_ok"] is False for r in q) else "")
            for c in CHAINS for q in [[r for r in rs_all if r["chain"] == c and r["perf_ok"] is not None]] if q) + "."]
        kept = [r for r in rs_all if (r["chain"], r["scaffold"]) in calibrated]

        out += ["", "### 2. Floor and ceiling", "",
                "| chain | step | runs | strict pass | flag | " + " | ".join(f"{sc}: strict pass" for sc in scaffolds) + " |",
                "|---|---|---|---|---|" + "---|" * len(scaffolds)]
        for c in CHAINS:
            rs = [r for r in kept if r["chain"] == c and r["strict"] is not None]
            if not rs:
                if any(r["chain"] == c for r in rs_all):
                    out.append(f"| {c} | {first[c]} | 0 | – | not calibrated |" + " – |" * len(scaffolds))
                continue
            p = st.mean(r["strict"] for r in rs)
            flag = "**ceiling**" if p >= 0.9 else "**floor**" if p <= 0.1 else ""
            per = [(lambda q: f"{int(sum(x['strict'] for x in q))}/{len(q)}" if q else "not calibrated")([r for r in rs if r["scaffold"] == sc]) for sc in scaffolds]
            out.append(f"| {c} | {first[c]} | {len(rs)} | {int(sum(r['strict'] for r in rs))}/{len(rs)} = {p:.2f} | {flag} | " + " | ".join(per) + " |")

        out += ["", "### 3. Spread per layer", "",
                "Cells are scaffold × strategy within a chain (calibrated scaffolds). `sd within`: pooled sd of the runs within a "
                "cell. `ICC`: ICC(1,1) over the cells. `within share`: the within-cell share of the sum of squares.", "",
                "| chain | step | layer | runs | runs per cell | mean | cell means, min to max | sd within | ICC | within share |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for c in CHAINS:
            here = [r for r in kept if r["chain"] == c]
            for key, name, fmt in LAYERS:
                a = cells(here, key)
                va = [x for g in a for x in g]
                if not va:
                    continue
                i = icc(a)
                means = [st.mean(g) for g in a]
                sizes = sorted({len(g) for g in a})
                out.append(f"| {c} | {first[c]} | {name} | {len(va)} | {sizes[0] if len(sizes) == 1 else f'{sizes[0]} to {sizes[-1]}'} | {num(st.mean(va), fmt)} | "
                           f"{num(min(means), fmt)} to {num(max(means), fmt)} | {num(i[1], fmt)} | {num(i[0])} | {num(i[2])} |")

        out += ["", "### Cell means (description)", "",
                "| chain | step | scaffold | strategy | runs | finished | strict pass | " + " | ".join(n for _, n, _ in LAYERS[1:]) + " |",
                "|---|---|---|---|---|---|---|" + "---|" * (len(LAYERS) - 1)]
        for c in CHAINS:
            for sc in scaffolds:
                for g in strategies:
                    rs = [r for r in rs_all if r["chain"] == c and r["scaffold"] == sc and r["strategy"] == g]
                    if not rs:
                        continue
                    s = [r["strict"] for r in rs if r["strict"] is not None]
                    out.append(f"| {c} | {first[c]} | {sc} | {g} | {len(rs)} | {sum(r['ending'] == 'finished' for r in rs)}/{len(rs)} | {int(sum(s))}/{len(s)} | "
                               + " | ".join(mean(rs, k, f) for k, _, f in LAYERS[1:]) + " |")
        out.append("")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
