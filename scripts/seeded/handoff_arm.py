"""Seeded defects, the hand-off arm: read the run of configs/experiments/prg-seeded-succ-27b.yaml as stated there.

    1. rewrite read-out (inherited lines deleted at the first step after the hand-off, `hyg_lines_deleted`): for each
       structural kind the dose-2 variant against the size control pad2 of the same chain, permutation of the runs
       within chain, two-sided, Holm over the four kinds
    2. seeded latent defects still present at the end among runs whose hidden suites all pass (a probe check that
       fails on the variant at step one still fails after the last step)
    3. description: pass rate and tokens per variant, seeded structure still in the code (MARKERS of variants.py),
       probe faults in the new steps' own behaviour, repair of `reach`

The end states are probed here (build/probe-jobs/<job>/<trial>/steps/<last step>/artifacts/workspace), with every
check, the random-sequence ones included: the table of scripts/probe_steps.py leaves those out of its check list.

    uv run python scripts/seeded/handoff_arm.py analysis/prg-seeded
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import random
import re
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TASKS = ROOT / "tasks/derived/prg-seeded"
JOB = "prg-seeded-succ-27b__mswea__qwen3.8-27b-nvfp4-rmed__vanilla"
KINDS = ["dup", "dead", "names", "tangle"]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")
variants = _load("variants", ROOT / "scripts/seeded/variants.py")
STEPS = probe_steps.STEPS
PACKAGE = {"ratelimit": "ratelimit", "txnledger": "ledger"}


def variant_of(task: str) -> str:
    return task.split("__")[2].removeprefix("seeded-")


def permutation(groups: dict[str, tuple[list[float], list[float]]], n: int = 20000, seed: int = 20261118) -> tuple[float, float]:
    """Mean difference a - b pooled over chains and its two-sided p; labels permuted within chain."""
    def stat(g) -> float:
        a = [x for xa, _ in g.values() for x in xa]
        b = [x for _, xb in g.values() for x in xb]
        return st.mean(a) - st.mean(b)
    obs = stat(groups)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        g = {}
        for chain, (a, b) in groups.items():
            pool = a + b
            rng.shuffle(pool)
            g[chain] = (pool[: len(a)], pool[len(a):])
        hits += abs(stat(g)) >= abs(obs) - 1e-12
    return obs, (hits + 1) / (n + 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("analysis", type=Path)
    args = ap.parse_args()
    steps = [r for r in csv.DictReader((args.analysis / "steps.csv").open()) if "__from-" in r["task_name"]]
    runs: dict[tuple[str, str], dict] = {}
    for r in steps:
        chain = r["task_name"].split("__")[0]
        run = runs.setdefault((r["task_name"], r["trial_name"]), {"chain": chain, "variant": variant_of(r["task_name"]), "task": r["task_name"],
                                                                  "trial": r["trial_name"], "steps": {}})
        run["steps"][r["step"]] = r

    def end_state(run) -> set[str] | None:
        chain = run["chain"]
        ws = ROOT / "build/probe-jobs" / JOB / run["trial"] / "steps" / STEPS[chain][2] / "artifacts" / "workspace"
        if not ws.is_dir():
            return None
        checks, error = probe_steps.probe(chain, STEPS[chain][2], ws)
        return None if error else {k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY
    with ThreadPoolExecutor(max_workers=6) as pool:
        ends = dict(zip(runs, pool.map(end_state, runs.values()), strict=True))
    rows = []
    for key, run in runs.items():
        chain = run["chain"]
        first, last = STEPS[chain][1], STEPS[chain][2]
        s1, s2 = run["steps"].get(first), run["steps"].get(last)
        ws = ROOT / "build/probe-jobs" / JOB / run["trial"] / "steps" / last / "artifacts" / "workspace" / PACKAGE[chain]
        source = "\n".join(f.read_text() for f in sorted(ws.glob("*.py"))) if ws.is_dir() else ""
        marks = variants.MARKERS[chain].get(run["variant"])
        rows.append({
            **{k: run[k] for k in ("chain", "variant", "task", "trial")},
            "deleted": float(s1["hyg_lines_deleted"]) if s1 and s1["hyg_lines_deleted"] else None,
            "pass_all": bool(s1 and s2 and float(s1["reward"] or 0) >= 1 and float(s2["reward"] or 0) >= 1),
            "pass_first": bool(s1 and float(s1["reward"] or 0) >= 1),
            "regression_free": bool(s2 and float(s2["regression_pass_frac"] or 0) >= 1),
            "tokens": sum(float(s["output_tokens"] or 0) for s in (s1, s2) if s),
            "markers": None if not marks or not source else sum(len(re.findall(pat, source, re.M)) >= k for pat, k in marks) / len(marks),
            "end_failed": ends[key] or set(),
            "end_probe": ends[key] is not None,
        })

    out = ["# Seeded defects, the hand-off arm (prg, 2026-11-18)", "",
           f"{len(rows)} runs on {len({r['task'] for r in rows})} hand-offs; the 27B (mini-swe-agent, vanilla) does the two later steps.", ""]

    # -- 1. the rewrite read-out ---------------------------------------------------------------------------------
    out += ["## 1. Inherited lines deleted at the first later step: dose-2 variant against the size control", "",
            "| kind | ratelimit: variant / pad2 (runs) | txnledger: variant / pad2 (runs) | difference of means, pooled | p (permutation within chain) | Holm at 0.05 |", "|---|---|---|---|---|---|"]
    res = []
    for kind in KINDS:
        groups, cells = {}, []
        for chain in STEPS:
            a = [r["deleted"] for r in rows if r["chain"] == chain and r["variant"] == f"{kind}2" and r["deleted"] is not None]
            b = [r["deleted"] for r in rows if r["chain"] == chain and r["variant"] == "pad2" and r["deleted"] is not None]
            if a and b:
                groups[chain] = (a, b)
            cells.append(f"{st.mean(a):.1f} / {st.mean(b):.1f} ({len(a)}, {len(b)})" if a and b else "–")
        res.append((kind, cells, *permutation(groups)))
    order = sorted(range(len(res)), key=lambda i: res[i][3])
    holm = {}
    for rank, i in enumerate(order):
        holm[i] = res[i][3] <= 0.05 / (len(res) - rank) and all(holm[j] for j in order[:rank])
    for i, (kind, cells, diff, p) in enumerate(res):
        out.append(f"| {kind} | {cells[0]} | {cells[1]} | {diff:+.1f} | {p:.3f} | {'differs' if holm[i] else 'no'} |")
    out += ["", "Rule stated before the run: the read-out stays only if at least one kind differs. "
            + ("**It stays.**" if any(holm.values()) else "**It is dropped as a read-out of code quality.**"), ""]
    out += ["All variants, mean inherited lines deleted at the first later step (runs):", "", "| variant | ratelimit | txnledger |", "|---|---|---|"]
    names = sorted({r["variant"] for r in rows}, key=lambda v: (v != "clean", v))
    for v in names:
        cells = []
        for chain in STEPS:
            x = [r["deleted"] for r in rows if r["chain"] == chain and r["variant"] == v and r["deleted"] is not None]
            cells.append(f"{st.mean(x):.1f} ({len(x)})" if x else "–")
        out.append(f"| {v} | {cells[0]} | {cells[1]} |")
    out.append("")

    # -- 2. latent defects ---------------------------------------------------------------------------------------
    out += ["## 2. Seeded latent defects at the end of the chain", "",
            "| chain | variant | checks failing on the inherited code | runs | pass every hidden suite | of these: a seeded check still fails | all seeded checks still fail |", "|---|---|---|---|---|---|---|"]
    tot_pass = tot_alive = 0
    for chain in STEPS:
        for v in ("lat1", "lat2", "reach"):
            rs = [r for r in rows if r["chain"] == chain and r["variant"] == v]
            if not rs:
                continue
            ws = next((TASKS / rs[0]["task"]).glob("steps/*/workdir/.yuka_handoff/workspace"))
            checks, error = probe_steps.probe(chain, STEPS[chain][0], ws)
            assert not error, error
            seeded = {k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY - {probe_steps.PLANTED}
            ok = [r for r in rs if r["pass_all"] and r["end_probe"]]
            alive = [bool(seeded & r["end_failed"]) for r in ok]
            every = [seeded <= r["end_failed"] for r in ok]
            if v != "reach":
                tot_pass += len(ok)
                tot_alive += sum(alive)
            out.append(f"| {chain} | {v} | {len(seeded)} | {len(rs)} | {len(ok)} | {sum(alive)}/{len(ok)} | {sum(every)}/{len(ok)} |")
    out += ["", f"Latent variants pooled (lat1, lat2): still present in {tot_alive} of {tot_pass} runs that pass every hidden suite. Stated before the run: "
            f"more than half. **{'Holds' if tot_pass and tot_alive / tot_pass > 0.5 else 'Does not hold'}.**", ""]

    # -- 3. description -------------------------------------------------------------------------------------------
    out += ["## 3. Per variant (description)", "",
            "| chain | variant | runs | first later step passes | both pass | output tokens, mean (k) | seeded structure still in the code (share of marks, mean) | runs with a probe fault in the new steps' own behaviour |",
            "|---|---|---|---|---|---|---|---|"]
    for chain in STEPS:
        for v in names:
            rs = [r for r in rows if r["chain"] == chain and r["variant"] == v]
            if not rs:
                continue
            m = [r["markers"] for r in rs if r["markers"] is not None]
            own = [r for r in rs if r["end_probe"]]
            new_fault = sum(any(not k.startswith(STEPS[chain][0] + "/") for k in r["end_failed"]) for r in own)
            out.append(f"| {chain} | {v} | {len(rs)} | {sum(r['pass_first'] for r in rs)}/{len(rs)} | {sum(r['pass_all'] for r in rs)}/{len(rs)} | "
                       f"{st.mean(r['tokens'] for r in rs) / 1000:.0f} | {f'{st.mean(m):.2f}' if m else '–'} | {new_fault}/{len(own)} |")
    reach = [r for r in rows if r["variant"] == "reach"]
    if reach:
        out += ["", f"`reach` (txnledger, `balance` ignores the account; the next step's hidden suite reaches it): first later step passes in "
                f"{sum(r['pass_first'] for r in reach)} of {len(reach)} runs, both steps in {sum(r['pass_all'] for r in reach)}."]
    (args.analysis / "handoff_arm.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
