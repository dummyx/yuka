"""Quoted earlier requests on jpatch `sequences`: read the run of configs/experiments/prg-jpatch-seq-quote-r1.yaml as
stated there (written 2026-11-20, before the run).

    quote  the runs of prg-jpatch-seq-quote-r1/-r2 (Terminus-2)
    none   the 84 Terminus-2 runs of analysis/prg-jpatch-seq-rep and the runs of prg-jpatch-seq-none-r1/-r2

Per run: `regressed` (a test of an earlier step's suite fails at the end: regression_pass_frac < 1), `passed`
(strict reward 1), `invert` (an `invert_patch` test among the failed ones), `own` (the step's own suite passes).
Tested, quote against none: fewer `regressed`, more `passed`; Fisher's exact test on runs and a permutation test of
the arm labels within hand-off, two-sided, Holm over the two.

    uv run python scripts/jpatch_quote_eval.py --out analysis/prg-jpatch-seq-quote/report.md
"""
from __future__ import annotations

import argparse
import csv
import random
import statistics as st
from collections import defaultdict
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = "terminus2"


def fisher(a: int, b: int, c: int, d: int) -> float:
    n, r1, c1 = a + b + c + d, a + b, a + c
    if not r1 or not c1 or r1 == n or c1 == n:
        return 1.0

    def p(x: int) -> float:
        return comb(c1, x) * comb(n - c1, r1 - x) / comb(n, r1)
    p0 = p(a)
    return sum(p(x) for x in range(max(0, r1 + c1 - n), min(r1, c1) + 1) if p(x) <= p0 * (1 + 1e-9))


def within_handoff(x: list[dict], y: list[dict], key: str, n: int = 20000, seed: int = 20261120) -> float:
    """Arm labels permuted within each hand-off; statistic: difference of the two arms' overall rates."""
    by = defaultdict(list)
    for r in x:
        by[r["handoff"]].append((r[key], 0))
    for r in y:
        by[r["handoff"]].append((r[key], 1))

    def stat(groups) -> float:
        a = [v for g in groups for v, arm in g if arm == 0]
        b = [v for g in groups for v, arm in g if arm == 1]
        return st.mean(a) - st.mean(b)
    groups = list(by.values())
    obs, rng, hits = stat(groups), random.Random(seed), 0
    for _ in range(n):
        perm = []
        for g in groups:
            labels = [arm for _, arm in g]
            rng.shuffle(labels)
            perm.append([(v, arm) for (v, _), arm in zip(g, labels, strict=True)])
        hits += abs(stat(perm)) >= abs(obs) - 1e-12
    return (hits + 1) / (n + 1)


def runs(analysis: Path, jobs: tuple[str, ...]) -> list[dict]:
    out = []
    for r in csv.DictReader((analysis / "steps.csv").open()):
        if r["agent_label"] != AGENT or r["step"] != "sequences" or not r["task_name"].startswith("jpatch__from-"):
            continue
        if not r["job_name"].startswith(jobs):
            continue
        out.append({"handoff": r["task_name"].split("__", 2)[2], "job": r["job_name"].split("__")[0],
                    "regressed": float(r["regression_pass_frac"] or 0) < 1, "passed": float(r["reward"] or 0) >= 1,
                    "invert": "test_invert" in (r["failed_tests"] or ""), "own": r["step_pass"] == "1",
                    "tokens": float(r["output_tokens"] or 0), "ending": r["ending"]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    old = runs(ROOT / "analysis/prg-jpatch-seq-rep", ("prg-jpatch-seq-succ", "prg-jpatch-seq-human", "prg-jpatch-seq-rep"))
    new = runs(ROOT / "analysis/prg-jpatch-seq-quote", ("prg-jpatch-seq-quote-r", "prg-jpatch-seq-none-r"))
    quote = [r for r in new if r["job"].startswith("prg-jpatch-seq-quote")]
    none_new = [r for r in new if r["job"].startswith("prg-jpatch-seq-none")]
    none = old + none_new

    def frac(rs, k) -> str:
        return f"{sum(r[k] for r in rs)}/{len(rs)}" if rs else "–"
    out = ["# Quoted earlier requests on jpatch `sequences`, Terminus-2 (prg)", "",
           "| cell | runs | broke earlier behaviour | `invert_patch` broken | step's own suite passes | strict pass | output tokens, median (k) | endings |",
           "|---|---|---|---|---|---|---|---|"]
    for name, rs in (("quote", quote), ("none, all", none), ("none, 84 earlier runs", old), ("none, new runs", none_new)):
        if rs:
            ends = ", ".join(f"{k} {v}" for k, v in sorted(defaultdict(int, {e: sum(r["ending"] == e for r in rs) for e in {r["ending"] for r in rs}}).items()))
            out.append(f"| {name} | {len(rs)} | {frac(rs, 'regressed')} | {frac(rs, 'invert')} | {frac(rs, 'own')} | {frac(rs, 'passed')} | "
                       f"{st.median(r['tokens'] for r in rs) / 1000:.0f} | {ends} |")
    if quote:
        tests = []
        for label, key, sign in (("1. fewer runs break earlier behaviour with the quote", "regressed", -1),
                                 ("2. more runs pass with the quote", "passed", +1)):
            a, c = sum(r[key] for r in quote), sum(r[key] for r in none)
            diff = a / len(quote) - c / len(none)
            tests.append((label, diff, sign, fisher(a, len(quote) - a, c, len(none) - c), within_handoff(quote, none, key)))
        order = sorted(range(len(tests)), key=lambda i: tests[i][3])
        holm = {}
        for rank, i in enumerate(order):
            holm[i] = tests[i][3] <= 0.05 / (len(tests) - rank) and all(holm[j] for j in order[:rank])
        out += ["", "| stated before the run | quote − none | Fisher p | within hand-off p | Holm at 0.05 on Fisher |", "|---|---|---|---|---|"]
        for i, (label, diff, sign, pf, pp) in enumerate(tests):
            verdict = "holds" if holm[i] and diff * sign > 0 else ("opposite" if holm[i] else "not shown")
            out.append(f"| {label} | {diff:+.3f} | {pf:.3g} | {pp:.3g} | {verdict} |")
        if none_new:
            out += ["", f"Drift check, new none runs against the 84 earlier ones: broke earlier behaviour {frac(none_new, 'regressed')} against "
                    f"{frac(old, 'regressed')} (Fisher p = {fisher(sum(r['regressed'] for r in none_new), sum(not r['regressed'] for r in none_new), sum(r['regressed'] for r in old), sum(not r['regressed'] for r in old)):.2g}); "
                    f"strict pass {frac(none_new, 'passed')} against {frac(old, 'passed')}."]
        out += ["", "Per hand-off (quote / none): broke earlier behaviour, strict pass", "", "| hand-off | quote | none |", "|---|---|---|"]
        for h in sorted({r["handoff"] for r in quote + none}):
            q = [r for r in quote if r["handoff"] == h]
            n = [r for r in none if r["handoff"] == h]
            out.append(f"| {h[-40:]} | {frac(q, 'regressed')}, {frac(q, 'passed')} | {frac(n, 'regressed')}, {frac(n, 'passed')} |")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
