"""Does the writer's way of use show up after a hand-off? Read the run of configs/experiments/prg-gridcalc-first-succ.yaml
as stated there (written 2026-11-22, before the run).

Per successor run, after its `recalc` step: `missed`, the behaviours (probe groups of kind "behaviour" of `formulas`
and `recalc`, scripts/gridcalc_quality.py) the code misses, all of them if the probe cannot import it; `passed`,
strict reward 1. Per hand-off the mean over its runs; tested, tdd-written against vanilla-written: (1) fewer
behaviours missed, (2) more strict passes; writer-strategy labels permuted among the hand-offs within writer
scaffold, two-sided, 0.05, Holm over the two. The rest is description.

    uv run python scripts/probe_steps.py jobs/prg-gridcalc-first-succ__* --out analysis/prg-gridcalc-first/probes_succ.csv
    uv run python scripts/gridcalc_handoff_eval.py analysis/prg-gridcalc-first/probes_succ.csv \
        --first analysis/prg-gridcalc-first/probes.csv --out analysis/prg-gridcalc-first/handoff.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEP = "recalc"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


quality = _load("gridcalc_quality", ROOT / "scripts/gridcalc_quality.py")
probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")


def n_behaviours(step: str) -> int:
    checks, error = probe_steps.probe("gridcalc", step, ROOT / "build/seeded/reference/gridcalc" / step)
    assert not error, error
    return len({"/".join(c.split("/")[:2]) for c in checks if quality.kind(c) == "behaviour"})


def behaviours(row: dict, total: int) -> set[str] | int:
    if row["probe_error"]:
        return total
    return {"/".join(c.split("/")[:2]) for c in quality.failed(row) if quality.kind(c) == "behaviour"}


def writer_of(task: str) -> tuple[str, str]:
    """gridcalc__from-formulas__<scaffold>-qwen3.8-27b-nvfp4-rmed-<strategy>__<hash> -> (scaffold, strategy)."""
    label = task.split("__")[2]
    return label.split("-")[0], label.rsplit("-", 1)[1]


def permutation(units: list[dict], key: str, n: int = 20000, seed: int = 20261122) -> tuple[float, float]:
    """tdd - vanilla of the hand-off means of `key`; strategy labels permuted among hand-offs within writer scaffold."""
    def diff(labels) -> float:
        return (st.mean(u[key] for u, g in zip(units, labels, strict=True) if g == "tdd")
                - st.mean(u[key] for u, g in zip(units, labels, strict=True) if g == "vanilla"))
    obs = diff([u["strategy"] for u in units])
    groups: dict[str, list[int]] = {}
    for i, u in enumerate(units):
        groups.setdefault(u["scaffold"], []).append(i)
    rng, hits = random.Random(seed), 0
    for _ in range(n):
        labels = [None] * len(units)
        for idx in groups.values():
            perm = [units[i]["strategy"] for i in idx]
            rng.shuffle(perm)
            for i, g in zip(idx, perm, strict=True):
                labels[i] = g
        hits += abs(diff(labels)) >= abs(obs) - 1e-12
    return obs, (hits + 1) / (n + 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path, help="probe_steps.py table of the successor jobs")
    ap.add_argument("--first", type=Path, required=True, help="probe_steps.py table of the writers' first steps")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--experiment", default="prg-gridcalc-first-succ")
    args = ap.parse_args()
    total_first, total = n_behaviours("formulas"), n_behaviours(STEP)
    first = {r["trial"]: r for r in csv.DictReader(args.first.open()) if r["step"] == "formulas"}
    index = {e["task"]: e for e in json.loads((ROOT / "tasks/derived/prg-gridcalc-first-handoff/index.json").read_text())}

    runs = []
    for r in csv.DictReader(args.probes.open()):
        if r["experiment"] != args.experiment or r["step"] != STEP or not r["writer"]:
            continue
        scaffold, strategy = writer_of(r["task"])
        src = Path(index[r["task"]]["snapshot_source"]) if r["task"] in index else None
        pred = first.get(src.parts[src.parts.index("steps") - 1]) if src and "steps" in src.parts else None
        inherited = behaviours(pred, total_first) if pred else None
        end = behaviours(r, total)
        res = json.loads((ROOT / "jobs" / r["job"] / r["trial"] / "result.json").read_text())
        s = res["step_results"][0]
        runs.append({
            "task": r["task"], "trial": r["trial"], "scaffold": scaffold, "strategy": strategy,
            "missed": end if isinstance(end, int) else len(end), "passed": float(r["hidden_reward"] or 0) >= 1,
            "importable": not r["probe_error"],
            "inherited_still": (None if inherited is None or isinstance(end, int) or isinstance(inherited, int)
                                else len(inherited & end)),
            "inherited": None if inherited is None else (inherited if isinstance(inherited, int) else len(inherited)),
            "new_recalc": None if isinstance(end, int) else sum(b.startswith("recalc/") for b in end),
            "regressed": float(r["hidden_reward"] or 0) < 1 and r["hidden_step_pass"] in ("1", "1.0", "True"),
            "tokens": (s.get("agent_result") or {}).get("n_output_tokens") or 0,
            "ending": (s.get("exception_info") or {}).get("exception_type") or "normal"})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(runs[0]))
        w.writeheader()
        w.writerows(runs)

    units = []
    for task in sorted({r["task"] for r in runs}):
        rs = [r for r in runs if r["task"] == task]
        units.append({"task": task, "scaffold": rs[0]["scaffold"], "strategy": rs[0]["strategy"], "runs": len(rs),
                      "missed": st.mean(r["missed"] for r in rs), "passed": st.mean(r["passed"] for r in rs)})

    def frac(rs, k) -> str:
        v = [r[k] for r in rs if r[k] is not None]
        return f"{sum(v)}/{len(v)}" if v else "–"

    def mean(rs, k) -> str:
        v = [r[k] for r in rs if r[k] is not None]
        return f"{st.mean(v):.2f}" if v else "–"
    out = ["# Writer's way of use after a hand-off: the 27B (Terminus-2) does `recalc` on prg first steps", "",
           f"{len(runs)} runs on {len(units)} hand-offs; behaviours counted over `formulas` and `recalc` ({total} groups; "
           f"`formulas` alone {total_first}); code that cannot be imported misses all of them.", "",
           "| writer | hand-offs | runs | strict pass | behaviours missed, mean | importable | behaviours the inherited code missed, mean | of these still missed at the end, mean | `recalc` behaviours missed, mean | `formulas` suite broken while `recalc` passed | output tokens, median (k) | endings |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for sc in [*sorted({r["scaffold"] for r in runs}), "both"]:
        for g in ("vanilla", "tdd"):
            rs = [r for r in runs if r["strategy"] == g and (sc == "both" or r["scaffold"] == sc)]
            if not rs:
                continue
            ends: dict[str, int] = {}
            for r in rs:
                ends[r["ending"]] = ends.get(r["ending"], 0) + 1
            out.append(f"| {sc} {g} | {len({r['task'] for r in rs})} | {len(rs)} | {frac(rs, 'passed')} | {mean(rs, 'missed')} | {frac(rs, 'importable')} | "
                       f"{mean(rs, 'inherited')} | {mean(rs, 'inherited_still')} | {mean(rs, 'new_recalc')} | {frac(rs, 'regressed')} | "
                       f"{st.median(r['tokens'] for r in rs) / 1000:.0f} | " + ", ".join(f"{k} {v}" for k, v in sorted(ends.items())) + " |")
    tests = [("1. fewer behaviours missed after `recalc` on tdd-written hand-offs", "missed", -1),
             ("2. more strict passes on tdd-written hand-offs", "passed", +1)]
    res = [(label, sign, *permutation(units, key)) for label, key, sign in tests]
    order = sorted(range(len(res)), key=lambda i: res[i][3])
    holm: dict[int, bool] = {}
    for rank, i in enumerate(order):
        holm[i] = res[i][3] <= 0.05 / (len(res) - rank) and all(holm[j] for j in order[:rank])
    out += ["", "## Tested (hand-off means, labels permuted within writer scaffold)", "",
            "| statement | tdd − vanilla | p | Holm at 0.05 |", "|---|---|---|---|"]
    for i, (label, sign, diff, p) in enumerate(res):
        out.append(f"| {label} | {diff:+.3f} | {p:.4f} | {'holds' if holm[i] and diff * sign > 0 else ('opposite' if holm[i] else 'not shown')} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
