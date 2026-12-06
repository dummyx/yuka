"""Audit experiment: read the arms of configs/experiments/prg-audit-{sa,s,a}.yaml as stated in prg-audit-sa.yaml.

The cell without any addition ("none") is the existing runs of the 27B on the hand-offs each audit task was made
from (`audit_source` in the task index: prg-size4, prg-size2, prg-size3, prg-seeded).

    1. failed first steps (22 hand-offs): the first step's hidden suite passes at the end of the run (no test of the
       first step's module among the last step's failed tests; analysis/<experiment>/steps.csv)
    2. latent faults (11 9B hand-offs and 5 seeded ones): a probe check that failed on the inherited code still fails
       at the end of the run. The end states are probed here with every check (the table of probe_steps.py leaves
       the random-sequence checks out of its list)
    3. description: both read-outs per arm; on the 12 controls strict pass rate, output tokens and inherited lines
       deleted; probe faults in the later steps' own behaviour

Tests for 1 and 2 (stated for `sa` against "none", shown for every arm): Fisher's exact test on runs, and a
permutation test on per-hand-off rates with the arm labels permuted within chain; two-sided.

    uv run python scripts/audit_eval.py sa s a --out analysis/prg-audit/report.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import random
import statistics as st
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CELL = "mswea__qwen3.8-27b-nvfp4-rmed__vanilla"
BASE = {"prg-size4": "prg-size4-succ-27b", "prg-size2": "prg-size2-succ-27b", "prg-size3": "prg-size3-succ-27b", "prg-seeded": "prg-seeded-succ-27b"}
FIRST_MODULE = {"ratelimit": "test_bucket", "txnledger": "test_core"}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")
STEPS = probe_steps.STEPS


def fisher(a: int, b: int, c: int, d: int) -> float:
    n, r1, c1 = a + b + c + d, a + b, a + c
    if not r1 or not c1 or r1 == n or c1 == n:
        return 1.0

    def p(x: int) -> float:
        return comb(c1, x) * comb(n - c1, r1 - x) / comb(n, r1)
    p0 = p(a)
    return sum(p(x) for x in range(max(0, r1 + c1 - n), min(r1, c1) + 1) if p(x) <= p0 * (1 + 1e-9))


def permutation(a: list[dict], b: list[dict], key: str, n: int = 20000, seed: int = 20261118) -> float | None:
    """Per-hand-off rates of `key` in the two arms; labels permuted within chain; weighted difference of means."""
    def rates(rs):
        d = defaultdict(list)
        for r in rs:
            d[r["chain"], r["source"]].append(r[key])
        return [(chain, st.mean(v)) for (chain, _), v in d.items()]
    items = [(c, v, 0) for c, v in rates(a)] + [(c, v, 1) for c, v in rates(b)]

    def stat(items) -> float:
        total = weight = 0.0
        for chain in STEPS:
            x = [v for c, v, g in items if c == chain and g == 0]
            y = [v for c, v, g in items if c == chain and g == 1]
            if x and y:
                total += (len(x) + len(y)) * (st.mean(x) - st.mean(y))
                weight += len(x) + len(y)
        return total / weight if weight else 0.0
    if not a or not b:
        return None
    obs, rng, hits = stat(items), random.Random(seed), 0
    for _ in range(n):
        perm = []
        for chain in STEPS:
            sub = [it for it in items if it[0] == chain]
            labels = [it[2] for it in sub]
            rng.shuffle(labels)
            perm += [(c, v, g) for (c, v, _), g in zip(sub, labels, strict=True)]
        hits += abs(stat(perm)) >= abs(obs) - 1e-12
    return (hits + 1) / (n + 1)


def runs_of(experiment: str, job: str, tasks: dict[str, dict]) -> list[dict]:
    """One row per complete run (both later steps) of `experiment` on the given tasks: {task name: index entry}."""
    rows = [r for r in csv.DictReader((ROOT / "analysis" / experiment / "steps.csv").open())
            if r["kind"] == "derived" and r["task_name"] in tasks and r["job_name"] == job]
    by_trial = defaultdict(dict)
    for r in rows:
        by_trial[r["trial_name"]][int(r["step_index"])] = r
    out = []
    for trial, s in by_trial.items():
        if set(s) != {0, 1}:
            continue
        entry, chain = tasks[s[0]["task_name"]], s[0]["chain"]
        failed_last = json.loads(s[1]["failed_tests"] or "[]")
        out.append({
            "chain": chain, "task": s[0]["task_name"], "trial": trial, "job": job, "group": entry["audit_group"], "source": Path(entry["audit_source"]).name,
            "inherited": ROOT / entry["path"],
            "both": float(s[0]["reward"] or 0) >= 1 and float(s[1]["reward"] or 0) >= 1,
            "first_suite_ok": not any(FIRST_MODULE[chain] in f.split("::")[0] for f in failed_last),
            "tokens": sum(float(s[i]["output_tokens"] or 0) for i in (0, 1)),
            "deleted": float(s[0]["hyg_lines_deleted"]) if s[0]["hyg_lines_deleted"] else None,
        })
    return out


def probe_end(r: dict) -> set[str] | None:
    ws = ROOT / "build/probe-jobs" / r["job"] / r["trial"] / "steps" / STEPS[r["chain"]][2] / "artifacts" / "workspace"
    if not ws.is_dir():
        return None
    checks, error = probe_steps.probe(r["chain"], STEPS[r["chain"]][2], ws)
    return None if error else {k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("arms", nargs="+", choices=["sa", "s", "a"])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    index = {arm: {e["task"]: e for e in json.loads((ROOT / f"tasks/derived/prg-audit-{arm}/index.json").read_text())} for arm in args.arms}
    cells: dict[str, list[dict]] = {arm: runs_of(f"prg-audit-{arm}", f"prg-audit-{arm}__{CELL}", index[arm]) for arm in args.arms}
    # the cell without an addition: the existing runs on the source hand-offs (same task names in another set)
    any_arm = index[args.arms[0]]
    none = []
    for set_name, experiment in BASE.items():
        tasks = {t: e for t, e in any_arm.items() if Path(e["audit_source"]).parent.name == set_name}
        if tasks:
            none += runs_of(set_name, f"{experiment}__{CELL}", tasks)
    cells = {"none": none, **cells}

    # inherited failing checks per hand-off (the same code in every arm), and every run's end state
    first_arm = args.arms[0]
    inherited: dict[str, set[str]] = {}
    for task, e in index[first_arm].items():
        chain = e["chain"]
        ws = next((ROOT / e["path"]).glob("steps/*/workdir/.yuka_handoff/workspace"))
        checks, error = probe_steps.probe(chain, STEPS[chain][0], ws)
        first = STEPS[chain][0]
        inherited[task] = set() if error else ({k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY - {probe_steps.PLANTED, f"{first}/accounts/no_phantom"})
    every = [r for rs in cells.values() for r in rs]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for r, end in zip(every, pool.map(probe_end, every), strict=True):
            r["end"] = end
            first = STEPS[r["chain"]][0]
            r["still"] = None if end is None else bool(inherited[r["task"]] & end)
            r["still_share"] = None if end is None or not inherited[r["task"]] else len(inherited[r["task"]] & end) / len(inherited[r["task"]])
            r["new_fault"] = None if end is None else any(not k.startswith(first + "/") for k in end - {probe_steps.PLANTED})

    names = list(cells)
    out = ["# Audit experiment: what the successor is told (prg)", "",
           "Cells: `none` (the existing runs: next request and \"Review the code before extending it\"), `s` (earlier request quoted),",
           "`a` (audit, test and fix first), `sa` (check against the quoted request, test, fix, then start). The 27B does both later steps.", "",
           "Runs per cell and group: " + "; ".join(f"{c}: " + ", ".join(f"{g} {sum(r['group'] == g for r in rs)}" for g in ("failed", "latent", "seeded", "clean")) for c, rs in cells.items()) + ".", ""]

    def frac(rs, key) -> str:
        v = [r[key] for r in rs if r[key] is not None]
        return f"{sum(v)}/{len(v)}" if v else "–"

    def tests(a, b, key) -> str:
        x = [r for r in a if r[key] is not None]
        y = [r for r in b if r[key] is not None]
        if not x or not y:
            return "–"
        pf = fisher(sum(r[key] for r in x), sum(not r[key] for r in x), sum(r[key] for r in y), sum(not r[key] for r in y))
        return f"Fisher p = {pf:.3g}, per hand-off p = {permutation(x, y, key):.3g}"

    out += ["## 1. Failed first steps: the first step's hidden suite passes at the end", "",
            "| cell | ratelimit | txnledger | both chains | against `none` | both later steps pass (strict) |", "|---|---|---|---|---|---|"]
    for c in names:
        rs = [r for r in cells[c] if r["group"] == "failed"]
        per = [frac([r for r in rs if r["chain"] == ch], "first_suite_ok") for ch in STEPS]
        vs = "" if c == "none" else tests(rs, [r for r in cells["none"] if r["group"] == "failed"], "first_suite_ok")
        out.append(f"| {c} | {per[0]} | {per[1]} | {frac(rs, 'first_suite_ok')} | {vs} | {frac(rs, 'both')} |")
    out.append("")

    out += ["## 2. Latent faults: an inherited failing probe check still fails at the end", "",
            "| cell | 9B code, ratelimit | 9B code, txnledger | seeded | all | against `none` | share of the inherited failing checks still failing, mean |", "|---|---|---|---|---|---|---|"]
    for c in names:
        rs = [r for r in cells[c] if r["group"] in ("latent", "seeded")]
        per = [frac([r for r in rs if r["group"] == "latent" and r["chain"] == ch], "still") for ch in STEPS]
        vs = "" if c == "none" else tests(rs, [r for r in cells["none"] if r["group"] in ("latent", "seeded")], "still")
        share = [r["still_share"] for r in rs if r["still_share"] is not None]
        out.append(f"| {c} | {per[0]} | {per[1]} | {frac([r for r in rs if r['group'] == 'seeded'], 'still')} | {frac(rs, 'still')} | {vs} | {st.mean(share):.2f} |")
    out.append("")

    out += ["## 3. Description", "",
            "| cell | group | runs | both later steps pass | output tokens, mean (k) | inherited lines deleted at the first later step, mean | runs with a probe fault in the later steps' own behaviour |",
            "|---|---|---|---|---|---|---|"]
    for c in names:
        for g in ("clean", "failed", "latent", "seeded"):
            rs = [r for r in cells[c] if r["group"] == g]
            if rs:
                d = [r["deleted"] for r in rs if r["deleted"] is not None]
                out.append(f"| {c} | {g} | {len(rs)} | {frac(rs, 'both')} | {st.mean(r['tokens'] for r in rs) / 1000:.0f} | {st.mean(d):.1f} | {frac(rs, 'new_fault')} |")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(out) + "\n")
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        fields = ["cell", "chain", "group", "source", "trial", "both", "first_suite_ok", "still", "still_share", "new_fault", "tokens", "deleted"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for c, rs in cells.items():
            w.writerows({"cell": c, **{k: r[k] for k in fields[1:]}} for r in rs)
    print("\n".join(out))


if __name__ == "__main__":
    main()
