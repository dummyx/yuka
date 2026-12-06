"""Matched hand-off pairs (prg-q3): the read-out, as stated in configs/experiments/prg-q3-ab-r1.yaml before the run.

One row per run: what was inherited (chain, code, tests), the successor (scaffold), and at the end of the one step
    regression     an earlier hidden suite fails (verifier: regression_pass_frac < 1)
    survives       code `lat` only: a probe check that fails on the inherited code still fails
    tests_new      share of the new step's defect mutants, among those neither inherited suite detects, on which a
                   test in the end state fails (tests that pass on the reference of that step)
    rewrite        inherited lines deleted / inherited source lines (the definition of analysis/q2-validity-audit)
plus strict pass, behaviours of the new step missed, the share of the probe checks failing on the inherited code that
still fail (seeded and agent-written code), output tokens, how the step ended, what became of the inherited tests.
A run whose workspace the harness lost after the verifier ran is left out of the code read-outs (E47).

Statements (two-sided, 0.05, Holm over the four; labels permuted within the strata named):
    1. jpatch, agent-written bases:            `regression` is less frequent with the strong suite than with none   (base)
    2. ratelimit + txnledger, code lat:        `survives` is less frequent with the strong suite than with none      (chain x scaffold)
    3. every pair with arms n and s:           `tests_new` is higher with the strong suite than with none            (chain x scaffold x code)
    4. txnledger, no tests:                    `rewrite` is higher on dup than on its size control pad               (scaffold)

    uv run python scripts/seeded/q3_eval.py --out analysis/prg-q3/report.md
    uv run python scripts/seeded/q3_eval.py --experiments prg-q3-oracle --out analysis/q3/dryrun_oracle.md    # dry run on the oracle job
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

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))

from yuka.analysis import code, hygiene  # noqa: E402
from yuka.analysis.loader import StepRecord  # noqa: E402
from yuka.analysis.report import step_ending  # noqa: E402


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


profile = _load("matrix_profile", ROOT / "scripts/matrix_profile.py")
suites = _load("q3_suites", ROOT / "scripts/seeded/q3_suites.py")
probe_steps, tests_left, BOUNDARY = profile.probe_steps, profile.tests_left, suites.BOUNDARY
TASKS = ROOT / "tasks/derived/prg-q3"
EXPERIMENTS = ("prg-q3-ab-r1", "prg-q3-ab-r2", "prg-q3-j-r1", "prg-q3-j-r2")
SKIP = probe_steps.TYPE_ONLY | {probe_steps.PLANTED}


def snapshot(task: str) -> Path:
    return next((TASKS / task).glob("steps/*/workdir/.yuka_handoff/workspace"))


def failing(chain: str, step: str, ws: Path) -> set[str] | None:
    checks, error = probe_steps.probe(chain, step, ws)
    return None if error else {k for k, ok in checks.items() if not ok} - SKIP


def detected(tests: Path, chain: str, step: str, mutants: list[Path]) -> set[str]:
    """Mutants on which a test fails that passes on the reference of `step`."""
    if not tests.is_dir():
        return set()
    ref = tests_left.run_tests(tests, ROOT / "build/seeded/reference" / chain / step, chain)
    valid = {t for t, ok in (ref or {}).items() if ok}
    out = set()
    for m in mutants if valid else []:
        res = tests_left.run_tests(tests, m, chain)
        if res and any(not res.get(t, True) for t in valid):
            out.add(m.name)
    return out


def holm_adjusted(ps: list[float]) -> list[float]:
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adjusted = [1.0] * len(ps)
    previous = 0.0
    for rank, i in enumerate(order):
        previous = max(previous, min(1.0, ps[i] * (len(ps) - rank)))
        adjusted[i] = previous
    return adjusted


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--experiments", nargs="+", default=list(EXPERIMENTS))
    args = ap.parse_args()
    index = {t["task"]: t for t in json.loads((TASKS / "index.json").read_text())}

    # per task: what is failing on the inherited code, and which new-step mutants no inherited suite detects
    seeded, new_mutants = {}, {}
    for chain, (_, step) in BOUNDARY.items():
        mutants = profile.defect_mutants(chain, step)
        covered = set()
        for task, meta in index.items():
            if meta["chain"] == chain and meta["q3"]["tests"] != "n":
                covered |= detected(snapshot(task) / "tests", chain, step, mutants)
        new_mutants[chain] = [m for m in mutants if m.name not in covered]
    for task, meta in index.items():
        if meta["q3"]["code"] in ("lat", "base"):
            clean = failing(meta["chain"], BOUNDARY[meta["chain"]][0], suites.variant_workspace(meta["chain"], "clean")) or set()
            seeded[task] = (failing(meta["chain"], BOUNDARY[meta["chain"]][0], snapshot(task)) or set()) - clean
            assert seeded[task] or meta["q3"]["code"] == "base", task

    trials = []
    for job in sorted(p for p in args.jobs.iterdir() if p.is_dir() and p.name.split("__")[0] in args.experiments):
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and (p / "result.json").is_file()):
            task = Path(json.loads((trial / "config.json").read_text())["task"]["path"]).name
            if task in index:
                trials.append((job.name, trial, task))

    def one(t) -> dict:
        job, trial, task = t
        meta = index[task]
        chain, step = meta["chain"], meta["successor_steps"][0]
        res = json.loads((trial / "result.json").read_text())
        sr = (res.get("step_results") or [{}])[0]
        rf = trial / "steps" / step / "verifier" / "reward.json"
        reward = json.loads(rf.read_text()) if rf.is_file() else {}
        ws = trial / "steps" / step / "artifacts" / "workspace"
        lost = profile.workspace_lost(trial, step)
        status = StepRecord(name=step, index=0, agent_dir=trial / "steps" / step / "agent").agent_exit()
        exception = (sr.get("exception_info") or {}).get("exception_type")
        row = {"experiment": job.split("__")[0], "job": job, "trial": trial.name, "task": task, "chain": chain, "scaffold": job.split("__")[1],
               "code": meta["q3"]["code"], "tests": meta["q3"]["tests"], "base": meta["q3"].get("variant") or "",
               "ending": step_ending({"exception": exception, "agent_exit": status}) if sr else "no step result",
               "tokens": (sr.get("agent_result") or {}).get("n_output_tokens"),
               "strict": None if not reward else float(reward.get("reward") or 0) >= 1,
               "step_pass": None if not reward else float(reward.get("step_pass") or 0) >= 1,
               "regression": None if reward.get("regression_pass_frac") is None else float(reward["regression_pass_frac"] < 1),
               "workspace_lost": lost, "probe_ok": None, "survives": None, "inherited_faults_left": None, "own_missed": None,
               "tests_new": None, "rewrite": None,
               "deleted": None, "inherited_tests_deleted": None, "inherited_tests_modified": None, "tests_added": None}
        if lost or not ws.is_dir():
            return row
        end = failing(chain, step, ws)
        row["probe_ok"] = end is not None
        if end is not None:
            row["own_missed"] = len({"/".join(k.split("/")[:2]) for k in end if k.startswith(step + "/")})
            if seeded.get(task):
                row["inherited_faults_left"] = len(seeded[task] & end) / len(seeded[task])
                if meta["q3"]["code"] == "lat":
                    row["survives"] = float(bool(seeded[task] & end))
        if new_mutants[chain]:
            row["tests_new"] = len(detected(ws / "tests", chain, step, new_mutants[chain])) / len(new_mutants[chain])
        h = hygiene.compute(ws, snapshot(task))
        inherited = code.compute(snapshot(task), run_tools=False).sloc
        row["deleted"] = h.lines_deleted
        row["rewrite"] = h.lines_deleted / inherited if inherited else None
        row["inherited_tests_deleted"], row["inherited_tests_modified"], row["tests_added"] = h.baseline_tests_deleted, h.baseline_tests_modified, h.tests_added
        return row
    assert trials, f"no runs of {args.experiments} under {args.jobs}"
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, trials))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def cell(rs, key, fmt="{:.2f}") -> str:
        v = [r[key] for r in rs if r[key] is not None]
        return f"{fmt.format(st.mean(v))} ({len(v)})" if v else "–"

    def frac(rs, key) -> str:
        v = [r[key] for r in rs if r[key] is not None]
        return f"{int(sum(v))}/{len(v)}" if v else "–"

    out = ["# Matched hand-off pairs on prg (prg-q3)", "",
           f"{len(rows)} runs on {len({r['task'] for r in rows})} hand-offs. Lost workspaces: {sum(r['workspace_lost'] for r in rows)}. "
           f"End states the probe could not read: {sum(r['probe_ok'] is False for r in rows)}. Endings: "
           + ", ".join(f"{e} {sum(r['ending'] == e for r in rows)}" for e in sorted({r["ending"] for r in rows})) + ".", "",
           "New-step defect mutants no inherited suite detects: " + ", ".join(f"{c} {len(m)}" for c, m in new_mutants.items()) + ".", ""]

    # -- statements -------------------------------------------------------------------------------------------------
    def sel(pred):
        return [dict(r, arm=r["tests"]) for r in rows if pred(r)]
    stated = [
        ("1. jpatch, agent-written bases: fewer runs break earlier behaviour with the strong suite than with none",
         sel(lambda r: r["chain"] == "jpatch" and r["code"] == "base"), "regression", "arm", ("base",), ("s", "n"), -1),
        ("2. seeded latent defect: still present less often with the strong suite than with none",
         sel(lambda r: r["code"] == "lat"), "survives", "arm", ("chain", "scaffold"), ("s", "n"), -1),
        ("3. the successor's tests detect more of the new step's mutants with the strong suite than with none",
         sel(lambda r: r["code"] in ("clean", "lat", "base")), "tests_new", "arm", ("chain", "scaffold", "code", "base"), ("s", "n"), +1),
        ("4. txnledger: a larger share of the inherited code is rewritten on duplicated logic than on its size control",
         [dict(r, arm=r["code"]) for r in rows if r["chain"] == "txnledger" and r["code"] in ("dup", "pad")], "rewrite", "arm", ("scaffold",), ("dup", "pad"), +1),
    ]
    res = []
    for text, rs, key, label, strata, groups, sign in stated:
        a = [r[key] for r in rs if r[label] == groups[0] and r[key] is not None]
        b = [r[key] for r in rs if r[label] == groups[1] and r[key] is not None]
        if a and b:
            diff, p = profile.permutation(rs, key, label, strata, groups, seed=20261201)
        else:
            diff, p = float("nan"), 1.0
        res.append((text, a, b, groups, diff, p, sign))
    adjusted = holm_adjusted([r[5] for r in res])
    out += ["## Statements made before the run", "", "| statement | first group | second group | difference | permutation p | Holm-adjusted p | decision at 0.05 |", "|---|---|---|---|---|---|---|"]
    for (text, a, b, groups, diff, p, sign), adj in zip(res, adjusted, strict=True):
        verdict = "not shown" if adj > 0.05 else ("holds" if diff * sign > 0 else "differs in the OTHER direction")
        out.append(f"| {text} | {groups[0]}: {st.mean(a):.4f} ({len(a)}) | {groups[1]}: {st.mean(b):.4f} ({len(b)}) | {diff:+.4f} | {p:.6f} | {adj:.6f} | **{verdict}** |"
                   if a and b else f"| {text} | – | – | – | – | – | no runs |")
    out.append("")

    # -- description --------------------------------------------------------------------------------------------------
    out += ["## Per arm (description)", "",
            "| chain | scaffold | code | tests | runs | normal end | strict pass | earlier suite broken | latent defect still present | "
            "inherited probe faults left, share | new-step behaviours missed | new-step mutants their tests detect | rewrite share | "
            "inherited test files deleted / modified | output tokens (k) |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for chain in BOUNDARY:
        for scaffold in sorted({r["scaffold"] for r in rows}):
            for c in ("clean", "lat", "dup", "pad", "base"):
                for t in "ns":
                    rs = [r for r in rows if (r["chain"], r["scaffold"], r["code"], r["tests"]) == (chain, scaffold, c, t)]
                    if not rs:
                        continue
                    out.append(f"| {chain} | {scaffold} | {c} | {t} | {len(rs)} | {sum(r['ending'] == 'finished' for r in rs)}/{len(rs)} | {frac(rs, 'strict')} | "
                               f"{frac(rs, 'regression')} | {frac(rs, 'survives')} | {cell(rs, 'inherited_faults_left')} | {cell(rs, 'own_missed')} | {cell(rs, 'tests_new')} | {cell(rs, 'rewrite')} | "
                               f"{cell(rs, 'inherited_tests_deleted', '{:.1f}')} / {cell(rs, 'inherited_tests_modified', '{:.1f}')} | {cell([dict(r, k=(r['tokens'] or 0) / 1000) for r in rs], 'k', '{:.0f}')} |")
    out += ["", "## jpatch regression arm, per inherited code base (description)", "",
            "| base | inherited suite: cases, mutation score | earlier suite broken, no tests | with the suite |", "|---|---|---|---|"]
    for b in sorted({r["base"] for r in rows if r["chain"] == "jpatch"}):
        meta = index.get(f"jpatch__from-merge__q3-{b}-s", {}).get("q3", {})
        cells = [frac([r for r in rows if r["chain"] == "jpatch" and r["base"] == b and r["tests"] == t], "regression") for t in "ns"]
        out.append(f"| {b} | {meta.get('suite_cases')}, {meta.get('suite_mutation_score')} | " + " | ".join(cells) + " |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
