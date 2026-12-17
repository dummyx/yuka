"""Benchmark v2 suites (tasks/v2-greenfield, tasks/v2-brownfield): the quality profile per configuration and the
statements of a run, read from one-step runs. Written 2026-12-02, before E50 was read and before any model run of
the v2 suites on TSUBAME existed; tried on rows read before (the stored first steps of E52). The statements of a run
are NOT in this file: they are written in a statements file dated before the run (`--statements`), and without one
the script only describes.

One row per run of a task (a task is one step; the step's layers are those of scripts/v2_brown_readout.py):
    finished   the agent ended the step itself (report.step_ending == "finished")
    strict     the step's hidden suite and every earlier one pass
    regression an earlier hidden suite fails (brownfield)
    missed     behaviour groups of the probe suite failed / groups, at the step
    tests      share of the step's defect mutants on which a test of the run fails
    rewrite    inherited lines deleted / inherited source lines (brownfield)
    static     SLOC, function length, complexity, duplication, lint findings
    tokens_k   output tokens of the step (thousands)
    work       log10 of the VM instructions at the larger size against the reference (scripts/perf_probe.py)
    superlinear  the scaling probe reads the run as superlinear; kept only on tasks whose instruction implies the
               scaling (perf_probe.SPEC_IMPLIED) and None elsewhere (E52: on first steps there is nothing to read)
A run whose workspace the harness lost after the verifier ran is left out of the code layers (E47). A run the
scaling probe cannot read is left out of `work` and `superlinear` and counted.

best-of-2 vanilla (docs/design.md, Benchmark v2, Q5): consecutive vanilla runs of one model x scaffold x task, in the
order they started, are paired; of a pair the run is kept that (1) ended normally, (2) left code, (3) has fewer lint
findings, (4) has less duplication, in that order, ties to the first; its tokens are the sum of the two. Nothing the
agent could not see decides. The pairs form the arm `best-of-2`; an unpaired last run is dropped from that arm.

Profile: per configuration (model x scaffold x strategy, `best-of-2` shown as a strategy) and per factor level, the
mean over tasks of the task's mean (tasks weigh equally), per suite and over both.

Statements file (JSON list). Each entry: id, text, kind, layer, factor, groups, strata, and optionally suite
("greenfield" | "brownfield"), tasks (a list), margin.
    kind "difference"   two groups; labels permuted within the strata; two-sided p (matrix_profile.permutation)
    kind "omnibus"      three or more groups; between-group sum of squares, permuted within the strata
    kind "equivalence"  two groups; the estimate is the mean over strata of (mean of group 1 - mean of group 2);
                        its interval is a percentile bootstrap that resamples runs within stratum x group
                        (10,000 draws, fixed seed). The two are read as equivalent when the interval lies inside
                        (-margin, +margin): two one-sided tests at level alpha (Lakens 2017).
A difference statement may carry "direction": "+" or "-" (group 1 minus group 2); it then holds only with that sign.
The `best-of-2` arm is made of vanilla runs: it enters a statement only where it is named as a group, never together
with `vanilla` (the two share runs; that comparison is description), and never a statement on another factor.
Family: Holm at 0.05 over the difference and omnibus statements; the equivalence statements share 0.05 by
Bonferroni (interval level 1 - 2 * 0.05 / m for m equivalence statements). Every run with the outcome counts.

    uv run python scripts/v2_profile.py --experiments <name> ... --statements <file.json> --out analysis/<name>/profile.md
    uv run python scripts/v2_profile.py --rows analysis/v2-green-stored/report.csv --source "TSUBAME, 27B FP8 (budgeted regime)" \
        --statements analysis/v2-green-stored/dryrun_statements.json --out analysis/v2-green-stored/dryrun_profile.md   # dry run
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


brown = _load("v2_brown_readout", ROOT / "scripts/v2_brown_readout.py")
perf_probe = _load("perf_probe", ROOT / "scripts/perf_probe.py")
window_retention = _load("window_retention", ROOT / "scripts/window_retention.py")
crosstest = _load("crosstest_sampling_readout", ROOT / "scripts/crosstest_sampling_readout.py")
run_pure_crosstest = crosstest.run_pure_crosstest
profile = brown.profile
num = brown.num

GREEN, BROWN = ROOT / "tasks/v2-greenfield", ROOT / "tasks/v2-brownfield"
CHAINS = ("ratelimit", "txnledger", "jpatch", "cronspec", "gridcalc")
DERIVED_ARMS = ("best-of-2", "tdd-bo2-static", "tdd-bo2-crosstest")
LAYERS = [("finished", "ended normally", "{:.2f}"), ("strict", "strict pass", "{:.2f}"), ("regression", "earlier suite broken", "{:.2f}"),
          ("missed", "behaviours missed", "{:.3f}"), ("tests", "mutants their tests detect", "{:.2f}"), ("rewrite", "rewrite share", "{:.3f}"),
          ("sloc", "SLOC", "{:.0f}"), ("function_length_mean", "function length", "{:.1f}"), ("cc_mean", "complexity", "{:.2f}"),
          ("duplication_ratio", "duplication", "{:.3f}"), ("ruff_violations", "lint findings", "{:.1f}"), ("tokens_k", "output tokens (k)", "{:.0f}"),
          ("work", "work against the reference, log10", "{:+.2f}"), ("superlinear", "superlinear (where the task implies scaling)", "{:.2f}"),
          ("heap_live_ratio", "heap live ratio (500/100)", "{:.2f}")]
BOOL = ("workspace_lost", "probe_ok", "perf_ok")


def build_rows(experiments: list[str], jobs: Path) -> list[dict]:
    index = {t["task"]: t for t in json.loads((BROWN / "index.json").read_text())}
    first = {c: profile.chain_steps(c)[0] for c in CHAINS}
    places = {task: (m["chain"], m["successor_steps"][0]) for task, m in index.items()} | {c: (c, s) for c, s in first.items()}
    ctx = {"total": {p: profile.n_behaviours(*p) for p in set(places.values())},
           "mutants": {p: profile.defect_mutants(*p) for p in set(places.values())}}
    ref_path = ROOT / "analysis/q2-validity-audit/perf_reference.json"
    if ref_path.is_file():
        ref = json.loads(ref_path.read_text())
    else:
        refs = perf_probe.compute_reference_baselines()
        ref = {f"{c}/{s}": v for (c, s), v in refs.items()}
        ref_path.parent.mkdir(parents=True, exist_ok=True)
        ref_path.write_text(json.dumps(ref, indent=2) + "\n")
    todo = []
    for job in sorted(p for p in jobs.iterdir() if p.is_dir() and p.name.split("__")[0] in experiments):
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and (p / "result.json").is_file()):
            task = Path(json.loads((trial / "config.json").read_text())["task"]["path"]).name
            if task in places:
                todo.append((job.name, trial, task))
    assert todo, f"no runs of {experiments} on the v2 suites under {jobs}"

    def one(t) -> dict:
        job, trial, task = t
        chain, step = places[task]
        snap = next((BROWN / task).glob("steps/*/workdir/.yuka_handoff/workspace")) if task in index else None
        row = {"task": task, "suite": "brownfield" if task in index else "greenfield", "model": job.split("__")[2],
               "started": json.loads((trial / "result.json").read_text()).get("started_at") or "",
               **brown.run_row(job, trial, chain, step, snap, ctx)}
        ws = trial / "steps" / step / "artifacts" / "workspace"
        p = {}
        if row["sloc"] is not None:
            p = perf_probe.probe_workspace(ws, chain, step, ref[f"{chain}/{step}"]["ins_5n"])
        ok = bool(p) and p["ins_scale"] is not None
        implied = (chain, step) in perf_probe.SPEC_IMPLIED
        heap_live_ratio = None
        if (chain, step) == ("ratelimit", "hardening") and row["sloc"] is not None:
            wr = window_retention.observe(job, trial.name, ws, repeat=1)
            if not wr["error"]:
                heap_live_ratio = wr["live_ratio"]
        row.update({"perf_ok": ok if p else None, "work": p.get("log10_ins_vs_ref") if ok else None,
                    "superlinear": float(p["superlinear"]) if p and implied and p["superlinear"] is not None else None,
                    "heap_live_ratio": heap_live_ratio})
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(one, todo))


def load_rows(path: Path, source: str | None) -> list[dict]:
    rows = brown.read_csv(path)
    for r in rows:
        for k in BOOL:
            if isinstance(r.get(k), str):
                r[k] = r[k] == "True"
        r.setdefault("task", r["chain"])
        r.setdefault("suite", "greenfield" if r["step"] == profile.chain_steps(r["chain"])[0] else "brownfield")
        r.setdefault("started", "")
        if "work" not in r:      # rows of scripts/v2_green_readout.py
            r["work"] = r.get("log10_ins_vs_ref")
            r["superlinear"] = r.get("superlinear") if (r["chain"], r["step"]) in perf_probe.SPEC_IMPLIED else None
        r.setdefault("rewrite", None)
        r.setdefault("heap_live_ratio", None)
    return [r for r in rows if source is None or r.get("source") == source]


def _static_key(r: dict) -> tuple:
    return (
        r["finished"],
        1 if (r["sloc"] or 0) > 0 else 0,
        -(r["ruff_violations"] if r["ruff_violations"] is not None else 9999.0),
        -(r["duplication_ratio"] if r["duplication_ratio"] is not None else 1.0),
    )


def best_of_2(rows: list[dict]) -> list[dict]:
    cells: dict[tuple, list[dict]] = {}
    for r in rows:
        if r["strategy"] == "vanilla":
            cells.setdefault((r["model"], r["scaffold"], r["task"]), []).append(r)
    out = []
    for _, rs in sorted(cells.items()):
        rs = sorted(rs, key=lambda r: (r["experiment"], r["started"], r["job"], r["trial"]))
        for a, b in zip(rs[0::2], rs[1::2], strict=False):
            kept = dict(a if _static_key(a) >= _static_key(b) else b)
            kept["strategy"] = "best-of-2"
            kept["tokens_k"] = (a["tokens_k"] or 0.0) + (b["tokens_k"] or 0.0)
            out.append(kept)
    return out


def best_of_2_tdd(rows: list[dict], jobs: Path) -> list[dict]:
    """Pair consecutive TDD runs per (model, scaffold, task) under static and zero-shim mutual cross-test selection."""
    cells: dict[tuple, list[dict]] = {}
    for r in rows:
        if r["strategy"] == "tdd":
            cells.setdefault((r["model"], r["scaffold"], r["task"]), []).append(r)
    pairs: list[tuple[dict, dict]] = []
    for _, rs in sorted(cells.items()):
        rs = sorted(rs, key=lambda r: (r["experiment"], r["started"], r["job"], r["trial"]))
        for a, b in zip(rs[0::2], rs[1::2], strict=False):
            pairs.append((a, b))

    def _eval_pair(pair: tuple[dict, dict]) -> tuple[dict, dict]:
        a, b = pair
        static_winner = a if _static_key(a) >= _static_key(b) else b
        tot_tok = (a["tokens_k"] or 0.0) + (b["tokens_k"] or 0.0)

        kept_static = dict(static_winner)
        kept_static["strategy"] = "tdd-bo2-static"
        kept_static["tokens_k"] = tot_tok

        cross_winner = static_winner
        both_ready = (
            a["finished"] == 1.0 and b["finished"] == 1.0
            and (a["sloc"] or 0) > 0 and (b["sloc"] or 0) > 0
        )
        if both_ready:
            wa = jobs / a["job"] / a["trial"] / "steps" / a["step"] / "artifacts" / "workspace"
            wb = jobs / b["job"] / b["trial"] / "steps" / b["step"] / "artifacts" / "workspace"
            if wa.is_dir() and wb.is_dir():
                aa = run_pure_crosstest(wa, wa, timeout=25)
                bb = run_pure_crosstest(wb, wb, timeout=25)
                ba = run_pure_crosstest(wb, wa, timeout=25)
                ab = run_pure_crosstest(wa, wb, timeout=25)
                a_valid = aa[1] > 1 and aa[0] == aa[1]
                b_valid = bb[1] > 1 and bb[0] == bb[1]
                a_pass_b = (ba[0] / ba[1]) if (b_valid and ba[1] > 0) else None
                b_pass_a = (ab[0] / ab[1]) if (a_valid and ab[1] > 0) else None
                if a_pass_b is not None and b_pass_a is not None and abs(a_pass_b - b_pass_a) > 1e-9:
                    cross_winner = a if a_pass_b > b_pass_a else b

        kept_cross = dict(cross_winner)
        kept_cross["strategy"] = "tdd-bo2-crosstest"
        kept_cross["tokens_k"] = tot_tok
        return kept_static, kept_cross

    if not pairs:
        return []
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_eval_pair, pairs))
    out: list[dict] = []
    for ks, kc in results:
        out.append(ks)
        out.append(kc)
    return out


def task_mean(rows: list[dict], key: str) -> float | None:
    """Mean over tasks of the task's mean."""
    by: dict[str, list[float]] = {}
    for r in rows:
        if r[key] is not None:
            by.setdefault(r["task"], []).append(r[key])
    return st.mean(st.mean(v) for v in by.values()) if by else None


OVERLAPPING_GROUPS = (
    {"best-of-2", "vanilla"},
    {"tdd", "tdd-bo2-static"},
    {"tdd", "tdd-bo2-crosstest"},
    {"tdd-bo2-static", "tdd-bo2-crosstest"},
)


def select(rows: list[dict], s: dict) -> list[dict]:
    groups = set(s["groups"])
    for pair in OVERLAPPING_GROUPS:
        assert not pair <= groups, f"{s['id']}: {sorted(pair)} share runs"
    derived_ok = s["factor"] == "strategy" and bool(groups & set(DERIVED_ARMS))
    return [r for r in rows if r[s["layer"]] is not None and r[s["factor"]] in groups
            and (derived_ok or r["strategy"] not in DERIVED_ARMS)
            and ("suite" not in s or r["suite"] == s["suite"]) and ("tasks" not in s or r["task"] in s["tasks"])]


def equivalence(rows: list[dict], s: dict, level: float, n: int = 10000, seed: int = 20261202) -> tuple[float, float, float, int]:
    """(estimate, low, high, strata used): mean over strata of mean(group 1) - mean(group 2), percentile bootstrap."""
    g1, g2 = s["groups"]
    cells: dict[tuple, dict[str, list[float]]] = {}
    for r in rows:
        cells.setdefault(tuple(r[k] for k in s["strata"]), {g1: [], g2: []})[r[s["factor"]]].append(r[s["layer"]])
    used = [c for c in cells.values() if c[g1] and c[g2]]
    assert used, f"{s['id']}: no stratum holds both groups"

    def est(draw) -> float:
        return st.mean(st.mean(draw(c[g1])) - st.mean(draw(c[g2])) for c in used)
    rng = random.Random(seed)
    boots = sorted(est(lambda v: rng.choices(v, k=len(v))) for _ in range(n))
    a = (1 - level) / 2
    return est(lambda v: v), boots[int(a * n)], boots[min(n - 1, int((1 - a) * n))], len(used)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiments", nargs="+")
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--rows", type=Path, help="a row table made before (dry runs)")
    ap.add_argument("--source", help="with --rows: keep the rows of this source")
    ap.add_argument("--statements", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.rows:
        rows = load_rows(args.rows, args.source)
    else:
        brown.write_csv(args.out.with_suffix(".csv"), build_rows(args.experiments, args.jobs))
        rows = load_rows(args.out.with_suffix(".csv"), None)
    assert rows, "no rows"
    for r in rows:
        r["finished"] = float(r["ending"] == "finished")
    rows += best_of_2(rows) + best_of_2_tdd(rows, args.jobs)

    models, scaffolds = sorted({r["model"] for r in rows}), sorted({r["scaffold"] for r in rows})
    strategies = sorted(
        {r["strategy"] for r in rows},
        key=lambda g: (g != "vanilla", g != "best-of-2", g != "tdd", g != "tdd-bo2-static", g != "tdd-bo2-crosstest", g),
    )
    single = [r for r in rows if r["strategy"] not in DERIVED_ARMS]
    out = ["# Benchmark v2 suites: profile per configuration", "",
           f"{len(single)} runs of one step on {len({r['task'] for r in rows})} tasks; "
           f"{sum(r['strategy'] == 'best-of-2' for r in rows)} best-of-2 vanilla pairs; "
           f"{sum(r['strategy'] == 'tdd-bo2-crosstest' for r in rows)} best-of-2 TDD pairs (static & mutual cross-test). "
           f"Workspaces lost by the harness: {sum(bool(r['workspace_lost']) for r in single)}. End states the behaviour probe could not read (counted as "
           f"missing every behaviour): {sum(r['probe_ok'] is False for r in single)}. End states the scaling probe could not read (left out of "
           f"that layer): {sum(r['perf_ok'] is False for r in single)}.", ""]

    def table(title: str, groups: list[tuple[str, list[dict]]]) -> None:
        out.extend([f"**{title}**", "", "| configuration | runs | " + " | ".join(n for _, n, _ in LAYERS) + " |", "|---|---|" + "---|" * len(LAYERS)])
        for name, rs in groups:
            if rs:
                out.append(f"| {name} | {len(rs)} | " + " | ".join(num(task_mean(rs, k), f) for k, _, f in LAYERS) + " |")
        out.append("")
    for suite in ("greenfield", "brownfield", None):
        rs_suite = [r for r in rows if suite is None or r["suite"] == suite]
        if not rs_suite or (suite is None and len({r["suite"] for r in rows}) < 2):
            continue
        out += [f"## {suite or 'Both suites'}", "", "Each figure is the mean over tasks of the task's mean (" + ", ".join(sorted({r["task"] for r in rs_suite})) + ").", ""]
        table("Per configuration", [(f"{m} × {sc} × {g}", [r for r in rs_suite if (r["model"], r["scaffold"], r["strategy"]) == (m, sc, g)])
                                    for m in models for sc in scaffolds for g in strategies])
        table("Per factor level", [(m, [r for r in rs_suite if r["model"] == m and r["strategy"] not in DERIVED_ARMS]) for m in models]
              + [(sc, [r for r in rs_suite if r["scaffold"] == sc and r["strategy"] not in DERIVED_ARMS]) for sc in scaffolds]
              + [(g, [r for r in rs_suite if r["strategy"] == g]) for g in strategies])
        table("Per task", [(t, [r for r in rs_suite if r["task"] == t and r["strategy"] not in DERIVED_ARMS]) for t in sorted({r["task"] for r in rs_suite})])

    if args.statements:
        spec = json.loads(args.statements.read_text())
        tests = [s for s in spec if s["kind"] in ("difference", "omnibus")]
        equiv = [s for s in spec if s["kind"] == "equivalence"]
        res = {}
        for s in tests:
            rs = select(rows, s)
            assert len({r[s["factor"]] for r in rs}) == len(s["groups"]), f"{s['id']}: a group has no runs"
            res[s["id"]] = (*profile.permutation(rs, s["layer"], s["factor"], tuple(s["strata"]), tuple(s["groups"])), len(rs))
        order = sorted(tests, key=lambda s: res[s["id"]][1])
        holm, alive = {}, True
        for i, s in enumerate(order):
            alive = alive and res[s["id"]][1] <= 0.05 / (len(order) - i)
            holm[s["id"]] = alive
        out += ["## Statements", "", f"From `{args.statements}`. Holm at 0.05 over the {len(tests)} difference and omnibus statements; the {len(equiv)} "
                "equivalence statements share 0.05 by Bonferroni.", "",
                "| statement | kind | layer | groups | strata | runs | statistic or estimate | p or interval | margin | holds |", "|---|---|---|---|---|---|---|---|---|---|"]
        for s in spec:
            head = f"| {s['id']}. {s['text']} | {s['kind']} | {s['layer']} | {' / '.join(s['groups'])} | {' × '.join(s['strata'])} |"
            if s["kind"] == "equivalence":
                level = 1 - 2 * 0.05 / len(equiv)
                rs = select(rows, s)
                e, lo, hi, k = equivalence(rs, s, level)
                out.append(f"{head} {len(rs)} ({k} strata) | {e:+.3f} | {lo:+.3f} to {hi:+.3f} ({100 * level:.1f}%) | ±{s['margin']} | "
                           f"{'**yes**' if -s['margin'] < lo and hi < s['margin'] else 'no'} |")
            else:
                stat, p, k = res[s["id"]]
                sign = s.get("direction") is None or (stat > 0) == (s["direction"] == "+")
                out.append(f"{head} {k} | {stat:+.4f} | p = {p:.4f} | – | {'**yes**' if holm[s['id']] and sign else 'no'} |")
        out.append("")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
