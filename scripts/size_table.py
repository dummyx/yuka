#!/usr/bin/env python3
"""Writer size x maintainer size: the tables for analysis/prg-size2 (see configs/experiments/prg-size2-writer-9b.yaml).

    uv run python scripts/size_table.py analysis/prg-size2/steps.csv [--out analysis/prg-size2/size.md]

Reads the step table of `yuka analyze` and groups the successor runs by who wrote the inherited code (human,
27B, 9B; from the predecessor label) and who continued it (model label of the run). Reports, per maintainer:
passes by writer and chain, mean fraction of hidden tests passed, and three kinds of test:
  * run level, pooled: Fisher's exact test (runs on the same hand-off are not independent: read as a screen);
  * hand-off level, stratified by chain: a permutation test on the per-hand-off pass rates, writer labels shuffled
    within each chain (only for writer classes with several hand-offs per chain, i.e. 27B against 9B);
  * the model-level SelfBias contrast: (own-model code - other-model code) summed over the two maintainers, with a
    bootstrap interval over hand-offs within chain.
When the successor does several steps the tables are given once per step after the hand-off and once per run
("every step passed", fraction = mean over the steps; a step that was never reached counts as failed).
No third-party packages.
"""
from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from math import comb
from pathlib import Path

WRITERS = ("human", "27B", "9B")


def writer_of(label: str) -> str | None:
    label = (label or "").lower()
    if label == "human":
        return "human"
    if "27b" in label:
        return "27B"
    if "9b" in label:
        return "9B"
    return None


def maintainer_of(label: str) -> str | None:
    label = (label or "").lower()
    return "27B" if "27b" in label else "9B" if "9b" in label else None


def fisher(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a, b], [c, d]]."""
    n, r1, c1 = a + b + c + d, a + b, a + c
    if n == 0 or r1 in (0, n) or c1 in (0, n):
        return 1.0
    def p(x: int) -> float:
        return comb(r1, x) * comb(n - r1, c1 - x) / comb(n, c1)
    p0 = p(a)
    return min(1.0, sum(p(x) for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1) if p(x) <= p0 * (1 + 1e-9)))


def load(path: Path) -> list[dict]:
    rows = []
    for r in csv.DictReader(path.open()):
        if r.get("kind") != "derived":
            continue
        w, m = writer_of(r.get("predecessor_label", "")), maintainer_of(r.get("model_label", ""))
        if w is None or m is None:
            continue
        frac = r.get("step_pass_frac")
        rows.append({"writer": w, "maint": m, "scaffold": r.get("agent_label"), "chain": r["chain"], "task": r["task_name"],
                     "trial": (r.get("job_name"), r.get("trial_name")), "step": r.get("step") or "", "pos": int(float(r.get("step_index") or 0)),
                     "writer_scaffold": (r.get("predecessor_label") or "").split("-")[0],
                     "reward": float(r["reward"] or 0), "frac": float(frac) if frac not in (None, "") else None,
                     "ending": r.get("ending") or "", "source": r.get("outcome_source") or "",
                     "tokens": float(r["output_tokens"]) if r.get("output_tokens") else None})
    return rows


def rate(rows: list[dict]) -> str:
    if not rows:
        return "–"
    k = sum(r["reward"] >= 1 for r in rows)
    return f"{k}/{len(rows)} ({k / len(rows):.2f})"


def mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def fmt(x: float | None, nd: int = 3) -> str:
    return "–" if x is None else f"{x:.{nd}f}"


def handoff_rates(rows: list[dict]) -> dict[tuple[str, str], tuple[str, float]]:
    """(chain, task) -> (writer, pass rate over its runs)."""
    by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by[(r["chain"], r["task"])].append(r)
    return {k: (v[0]["writer"], sum(x["reward"] >= 1 for x in v) / len(v)) for k, v in by.items()}


def perm_test(rows: list[dict], a: str, b: str, n_perm: int = 20000, seed: int = 0) -> tuple[float | None, float | None, int, int]:
    """Difference of mean per-hand-off pass rate (a - b), averaged over chains that have both; labels shuffled within chain."""
    per_chain: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for (chain, _), (w, rt) in handoff_rates(rows).items():
        if w in (a, b):
            per_chain[chain].append((w, rt))
    strata = [v for v in per_chain.values() if any(w == a for w, _ in v) and any(w == b for w, _ in v)]
    if not strata:
        return None, None, 0, 0
    def stat(strata_: list[list[tuple[str, float]]]) -> float:
        return sum(mean([r for w, r in s if w == a]) - mean([r for w, r in s if w == b]) for s in strata_) / len(strata_)
    obs = stat(strata)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_perm):
        shuffled = []
        for s in strata:
            labels = [w for w, _ in s]
            rng.shuffle(labels)
            shuffled.append(list(zip(labels, [r for _, r in s], strict=True)))
        hits += abs(stat(shuffled)) >= abs(obs) - 1e-12
    na = sum(w == a for s in strata for w, _ in s)
    nb = sum(w == b for s in strata for w, _ in s)
    return obs, (hits + 1) / (n_perm + 1), na, nb


def self_bias(rows: list[dict], n_boot: int = 5000, seed: int = 0) -> tuple[float | None, tuple[float, float] | None, dict]:
    """(27B on 27B code - 27B on 9B code) + (9B on 9B code - 9B on 27B code), from per-hand-off rates."""
    cells: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))   # (maint, writer) -> chain -> rates
    for m in ("27B", "9B"):
        for (chain, _), (w, rt) in handoff_rates([r for r in rows if r["maint"] == m]).items():
            if w in ("27B", "9B"):
                cells[(m, w)][chain].append(rt)
    need = [("27B", "27B"), ("27B", "9B"), ("9B", "9B"), ("9B", "27B")]
    chains = sorted(set.intersection(*[set(cells[c]) for c in need])) if all(cells[c] for c in need) else []
    if not chains:
        return None, None, {}
    def contrast(pick) -> float:
        cell = {c: mean([mean(pick(cells[c][ch])) for ch in chains]) for c in need}
        return (cell[("27B", "27B")] - cell[("27B", "9B")]) + (cell[("9B", "9B")] - cell[("9B", "27B")])
    obs = contrast(lambda xs: xs)
    rng = random.Random(seed)
    boots = sorted(contrast(lambda xs: [rng.choice(xs) for _ in xs]) for _ in range(n_boot))
    means = {c: mean([mean(cells[c][ch]) for ch in chains]) for c in need}
    return obs, (boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]), {"chains": chains, "cells": means}


def per_run(rows: list[dict]) -> list[dict]:
    """One row per successor run: passed = every step of the task passed, fraction = mean over its steps."""
    n_steps = max((r["pos"] for r in rows), default=0) + 1
    by: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["trial"]].append(r)
    out = []
    for steps in by.values():
        fracs = [r["frac"] for r in steps if r["frac"] is not None]
        ending = next((r["ending"] for r in sorted(steps, key=lambda r: r["pos"]) if r["reward"] < 1), steps[0]["ending"])
        out.append({**steps[0], "reward": float(len(steps) == n_steps and all(r["reward"] >= 1 for r in steps)),
                    "frac": sum(fracs) / n_steps if fracs else None, "ending": ending,
                    "source": "verifier-timeout" if any(r["source"] == "verifier-timeout" for r in steps) else ""})
    return out


def report(rows: list[dict]) -> str:
    out: list[str] = ["# Writer size x maintainer size (prg)", ""]
    chains = sorted({r["chain"] for r in rows})
    scaffolds = sorted({r["scaffold"] for r in rows})
    positions = sorted({r["pos"] for r in rows})
    out.append(f"Successor runs: {len({r['trial'] for r in rows})} ({len(rows)} steps); maintainer scaffolds: {', '.join(scaffolds)}; chains: {', '.join(chains)}.")
    timeouts = sum(r["source"] == "verifier-timeout" for r in rows)
    if timeouts:
        out.append(f"{timeouts} steps were scored 0 because the hidden tests ran into the verifier's time limit (their test fractions are unknown and left out of the fraction means).")
    out.append("")
    if len(positions) == 1:
        return "\n".join(out + section(rows, chains, "")) + "\n"
    for pos in positions:
        sel = [r for r in rows if r["pos"] == pos]
        names = ", ".join(sorted({f"{r['chain']} `{r['step']}`" for r in sel}))
        out += [f"## Step {pos + 1} after the hand-off ({names})", ""] + section(sel, chains, "#")
    out += ["## Whole run (every step after the hand-off passed)", ""] + section(per_run(rows), chains, "#")
    return "\n".join(out) + "\n"


def section(rows: list[dict], chains: list[str], h: str) -> list[str]:
    out: list[str] = []
    for m in ("27B", "9B"):
        mr = [r for r in rows if r["maint"] == m]
        if not mr:
            continue
        out += [f"{h}## Maintainer: {m}", "", "Steps passed (strict reward), by who wrote the inherited code:", "",
                "| chain | " + " | ".join(f"{w} code" for w in WRITERS) + " |", "|---|" + "---|" * len(WRITERS)]
        for ch in chains + ["all"]:
            sel = [r for r in mr if ch == "all" or r["chain"] == ch]
            out.append(f"| {ch} | " + " | ".join(rate([r for r in sel if r["writer"] == w]) for w in WRITERS) + " |")
        out += ["", "Hand-offs (distinct inherited code bases): " + ", ".join(
            f"{w} {len({r['task'] for r in mr if r['writer'] == w})}" for w in WRITERS) + ".", "",
            "Mean fraction of the step's hidden tests passed:", "",
            "| chain | " + " | ".join(f"{w} code" for w in WRITERS) + " |", "|---|" + "---|" * len(WRITERS)]
        for ch in chains + ["all"]:
            sel = [r for r in mr if (ch == "all" or r["chain"] == ch) and r["frac"] is not None]
            out.append(f"| {ch} | " + " | ".join(fmt(mean([r["frac"] for r in sel if r["writer"] == w])) for w in WRITERS) + " |")
        out += ["", "Tests:", ""]
        for a, b in (("human", "27B"), ("human", "9B"), ("27B", "9B")):
            ra, rb = [r for r in mr if r["writer"] == a], [r for r in mr if r["writer"] == b]
            if not ra or not rb:
                continue
            ka, kb = sum(r["reward"] >= 1 for r in ra), sum(r["reward"] >= 1 for r in rb)
            line = f"- {a} code against {b} code: {ka}/{len(ra)} against {kb}/{len(rb)}, Fisher p = {fisher(ka, len(ra) - ka, kb, len(rb) - kb):.3f} (run level)"
            if a != "human":
                d, p, na, nb = perm_test(mr, a, b)
                if d is not None:
                    line += f"; per hand-off within chain: difference {d:+.3f}, permutation p = {p:.3f} ({na} against {nb} hand-offs)"
            out.append(line)
        ends = defaultdict(int)
        for r in mr:
            ends[r["ending"] or "?"] += 1
        out += ["", "How steps ended: " + ", ".join(f"{k} {v}" for k, v in sorted(ends.items())) + ".", ""]
        ws = sorted({r["writer_scaffold"] for r in mr if r["writer"] != "human"})
        if len(ws) > 1:
            out += ["By the scaffold that wrote the code:", "", "| writer | " + " | ".join(ws) + " |", "|---|" + "---|" * len(ws)]
            for w in ("27B", "9B"):
                out.append(f"| {w} | " + " | ".join(rate([r for r in mr if r["writer"] == w and r["writer_scaffold"] == s]) for s in ws) + " |")
            out.append("")
    obs, ci, info = self_bias(rows)
    out += [f"{h}## SelfBias by model", ""]
    if obs is None:
        out.append("Not computable yet: it needs both maintainers on both models' code in at least one chain.")
    else:
        c = info["cells"]
        out += ["Mean per-hand-off pass rate, chains weighted equally (" + ", ".join(info["chains"]) + "):", "",
                "| maintainer | 27B code | 9B code |", "|---|---|---|",
                f"| 27B | {fmt(c[('27B', '27B')])} | {fmt(c[('27B', '9B')])} |",
                f"| 9B | {fmt(c[('9B', '27B')])} | {fmt(c[('9B', '9B')])} |", "",
                f"Own-model advantage summed over the two maintainers: {obs:+.3f} (bootstrap 95% interval over hand-offs "
                f"{ci[0]:+.3f} to {ci[1]:+.3f}). Zero means no model continues its own code better than the other model's."]
    return out + [""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("steps_csv", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    text = report(load(args.steps_csv))
    if args.out:
        args.out.write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
