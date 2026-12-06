"""Benchmark v2 brownfield calibration on prg (prg-v2-brown, E50): the read-out fixed before the run.

The four parts are those of the header of configs/experiments/prg-v2-brown-r1.yaml (2026-12-01). NOTHING IS TESTED:
with four runs per cell and task this sizes a design; it compares neither strategies nor scaffolds.

    1. Endings        per task x scaffold (16 runs), strategies shown apart; fewer than half ending normally
                      -> "not calibrated on prg": only its endings are reported
    2. Floor/ceiling  for the others: strict pass over the task's runs, flagged at >= 0.9 or <= 0.1; runs that broke
                      an earlier hidden suite counted apart
    3. Spread         for the others, per layer: mean, range of the cell means, sd within cells, ICC(1,1) over the
                      cells scaffold x strategy within task
    4. In whole chains the same step on prg (E42, E48, E49), the same layers, side by side (a description: other
                      dates, no hand-off note there, and a failed earlier step is part of what is inherited)

One row per run of the step:
    ending     report.step_ending: finished | budget | gave up | clock | error      ("normal" = finished)
    strict     the step's hidden suite and every earlier one pass (reward 1)
    missed     behaviour groups of the probe suite failed / groups, read at the step (1.0 if the probe cannot run)
    tests      share of the step's defect mutants on which one of the run's own tests fails
    rewrite    inherited lines deleted / inherited source lines (inherited: the reference snapshot here, the run's
               own code after the step before in a whole chain)
    static     SLOC, function length, complexity, duplication, lint findings of the end state
    tokens     output tokens of the step
A run whose workspace the harness lost after the verifier ran is left out of the code layers (E47).

    uv run python scripts/v2_brown_readout.py --out analysis/prg-v2-brown/report.md
    uv run python scripts/v2_brown_readout.py --experiments prg-v2-oracle --out analysis/prg-v2-brown/dryrun_oracle.md   # dry run on the oracle job
The in-chain rows (runs read before) are computed once and kept in <out dir>/inchain.csv; --refresh-inchain redoes them.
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
probe_steps, gridcalc_quality = profile.probe_steps, profile.gridcalc_quality
TASKS = ROOT / "tasks/v2-brownfield"
EXPERIMENTS = ("prg-v2-brown-r1", "prg-v2-brown-r2")
IN_CHAIN = ("prg-matrix-quote-r1", "prg-matrix-quote-r2", "prg-matrix-quote-r3", "prg-matrix-quote-r4",      # E42, E48
            "prg-matrix-quote-cg-r1", "prg-matrix-quote-cg-r2")                                              # E49
STATIC = profile.STATIC
LAYERS = [("strict", "strict pass", "{:.2f}"), ("missed", "behaviours missed, share", "{:.3f}"),
          ("tests", "mutants their tests detect, share", "{:.2f}"), ("rewrite", "rewrite share", "{:.3f}"),
          ("sloc", "SLOC", "{:.0f}"), ("function_length_mean", "function length", "{:.1f}"), ("cc_mean", "complexity", "{:.2f}"),
          ("duplication_ratio", "duplication", "{:.3f}"), ("ruff_violations", "lint findings", "{:.1f}"),
          ("tokens_k", "output tokens (k)", "{:.0f}")]


def missed_share(chain: str, step: str, ws: Path, total: int) -> tuple[float, bool]:
    """(share of behaviour groups failed, the probe ran). The rule of probe_steps.rows_for and matrix_profile."""
    checks, error = probe_steps.probe(chain, step, ws)
    if error:
        return 1.0, False
    failed = {k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY
    if chain == "txnledger" and step in ("core", "currency"):
        failed.discard(probe_steps.PLANTED)
    if chain == "gridcalc":
        failed = {k for k in failed if gridcalc_quality.kind(k) == "behaviour"}
    return len({"/".join(k.split("/")[:2]) for k in failed}) / total, True


def run_row(job: str, trial: Path, chain: str, step: str, inherited: Path | None, ctx: dict) -> dict:
    """The layers of one run at `step`. `inherited` is the code the step started from."""
    experiment, scaffold, _, strategy = job.split("__")
    res = json.loads((trial / "result.json").read_text())
    sr = next((s for s in res.get("step_results") or [] if s.get("step_name") == step), None)
    d = trial / "steps" / step
    rf = d / "verifier" / "reward.json"
    reward = json.loads(rf.read_text()) if rf.is_file() else {}
    exc = ((sr or {}).get("exception_info") or {}).get("exception_type") or ""
    status = StepRecord(name=step, index=0, agent_dir=d / "agent").agent_exit() or ""
    ws = d / "artifacts" / "workspace"
    lost = profile.workspace_lost(trial, step)
    row = {"experiment": experiment, "job": job, "trial": trial.name, "chain": chain, "step": step, "scaffold": scaffold, "strategy": strategy,
           "ending": step_ending({"exception": exc, "agent_exit": status}) if sr else "no step result",
           "agent_exit": status, "exception": exc,
           "strict": None if not reward else float(float(reward.get("reward") or 0) >= 1),
           "step_pass": None if not reward else float(float(reward.get("step_pass") or 0) >= 1),
           "regression": None if reward.get("regression_pass_frac") is None else float(reward["regression_pass_frac"] < 1),
           "workspace_lost": lost, "probe_ok": None, "missed": None, "tests": None, "rewrite": None,
           **{k: None for k in STATIC},
           "tokens_k": None if not sr else ((sr.get("agent_result") or {}).get("n_output_tokens") or 0) / 1000}
    if lost or not ws.is_dir() or not any(ws.iterdir()):
        return row
    row["missed"], row["probe_ok"] = missed_share(chain, step, ws, ctx["total"][chain, step])
    row["tests"] = profile.tests_share(ws, chain, ctx["mutants"][chain, step], step)
    if inherited is not None and inherited.is_dir():
        base = code.compute(inherited, run_tools=False).sloc
        row["rewrite"] = hygiene.compute(ws, inherited).lines_deleted / base if base else None
    m = code.compute(ws, run_tools=True).as_dict()
    for k in STATIC:
        row[k] = m.get(k)
    return row


def icc(groups: list[list[float]]) -> tuple[float, float, float]:
    """(ICC(1,1), sd within groups, within-group share of the sum of squares) of a one-way layout; nan where undefined."""
    gs = [g for g in groups if len(g) >= 2]
    n, k = sum(len(g) for g in gs), len(gs)
    if k < 2 or n <= k:
        return float("nan"), float("nan"), float("nan")
    grand = sum(sum(g) for g in gs) / n
    ssb = sum(len(g) * (st.mean(g) - grand) ** 2 for g in gs)
    ssw = sum(sum((x - st.mean(g)) ** 2 for x in g) for g in gs)
    msb, msw = ssb / (k - 1), ssw / (n - k)
    k0 = (n - sum(len(g) ** 2 for g in gs) / n) / (k - 1)
    denom = msb + (k0 - 1) * msw
    return ((msb - msw) / denom if denom > 1e-15 else float("nan")), msw ** 0.5, (ssw / (ssb + ssw) if ssb + ssw > 1e-15 else float("nan"))


def num(v, fmt="{:.2f}") -> str:
    return "–" if v is None or v != v else fmt.format(v)


def cells(rs: list[dict], key: str) -> list[list[float]]:
    """The values of a layer grouped by cell (scaffold x strategy)."""
    g: dict = {}
    for r in rs:
        if r[key] is not None:
            g.setdefault((r["scaffold"], r["strategy"]), []).append(r[key])
    return list(g.values())


def mean(rs: list[dict], key: str, fmt: str) -> str:
    v = [r[key] for r in rs if r[key] is not None]
    return num(st.mean(v), fmt) if v else "–"


def read_csv(path: Path) -> list[dict]:
    def conv(k, v):
        if v == "":
            return None
        if k in ("workspace_lost", "probe_ok", "inherited_passed"):
            return v == "True"
        try:
            return float(v)
        except ValueError:
            return v
    return [{k: conv(k, v) for k, v in r.items()} for r in csv.DictReader(path.open())]


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--experiments", nargs="+", default=list(EXPERIMENTS))
    ap.add_argument("--refresh-inchain", action="store_true")
    args = ap.parse_args()
    index = {t["task"]: t for t in json.loads((TASKS / "index.json").read_text())}
    places = [(m["chain"], m["successor_steps"][0], task) for task, m in index.items()]
    ctx = {"total": {(c, s): profile.n_behaviours(c, s) for c, s, _ in places},
           "mutants": {(c, s): profile.defect_mutants(c, s) for c, s, _ in places}}
    args.out.parent.mkdir(parents=True, exist_ok=True)

    # -- the calibration runs --------------------------------------------------------------------------------------
    todo, canaries = [], []
    for job in sorted(p for p in args.jobs.iterdir() if p.is_dir() and p.name.split("__")[0] in args.experiments):
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and (p / "result.json").is_file()):
            task = Path(json.loads((trial / "config.json").read_text())["task"]["path"]).name
            if task in index:
                todo.append((job.name, trial, task))
            else:
                r = (json.loads((trial / "result.json").read_text()).get("verifier_result") or {}).get("rewards") or {}
                canaries.append(float(r.get("reward") or 0) >= 1)
    assert todo, f"no runs of {args.experiments} under {args.jobs}"

    def one(t) -> dict:
        job, trial, task = t
        m = index[task]
        snap = next((TASKS / task).glob("steps/*/workdir/.yuka_handoff/workspace"))
        return {"task": task, **run_row(job, trial, m["chain"], m["successor_steps"][0], snap, ctx)}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, todo))
    write_csv(args.out.with_suffix(".csv"), rows)

    # -- the same steps inside whole chains (read before) ------------------------------------------------------------
    side_file = args.out.parent / "inchain.csv"
    if side_file.is_file() and not args.refresh_inchain:
        side = read_csv(side_file)
    else:
        todo = []
        for job in sorted(p for p in (ROOT / "jobs").iterdir() if p.is_dir() and p.name.split("__")[0] in IN_CHAIN):
            for trial in sorted(p for p in job.iterdir() if p.is_dir() and (p / "result.json").is_file()):
                for chain, step, _ in places:
                    if trial.name.split("__")[0] == chain and (trial / "steps" / step / "verifier" / "reward.json").is_file():
                        todo.append((job.name, trial, chain, step))

        def chain_one(t) -> dict:
            job, trial, chain, step = t
            steps = profile.chain_steps(chain)
            before = steps[:steps.index(step)]
            ok = []
            for s in before:
                f = trial / "steps" / s / "verifier" / "reward.json"
                ok.append(f.is_file() and float(json.loads(f.read_text()).get("reward") or 0) >= 1)
            prev = trial / "steps" / before[-1] / "artifacts" / "workspace"
            return {"inherited_passed": all(ok), **run_row(job, trial, chain, step, prev, ctx)}
        with ThreadPoolExecutor(max_workers=6) as pool:
            side = list(pool.map(chain_one, todo))
        write_csv(side_file, side)
        side = read_csv(side_file)
    rows = read_csv(args.out.with_suffix(".csv"))

    def at(rs, chain, step, **kw):
        return [r for r in rs if r["chain"] == chain and r["step"] == step and all(r[k] == v for k, v in kw.items())]

    scaffolds = sorted({r["scaffold"] for r in rows})
    strategies = sorted({r["strategy"] for r in rows}, key=lambda g: (g != "vanilla", g))
    out = ["# Benchmark v2 brownfield calibration on prg (prg-v2-brown)", "",
           "Nothing is tested. The read-out is the one fixed in `configs/experiments/prg-v2-brown-r1.yaml` before the run.", "",
           f"{len(rows)} runs of one step on {len({r['task'] for r in rows})} tasks ({' + '.join(args.experiments)}). "
           f"Canaries passed: {sum(canaries)}/{len(canaries)}. Workspaces lost by the harness: {sum(bool(r['workspace_lost']) for r in rows)}. "
           f"End states the probe could not read (counted as missing every behaviour): {sum(r['probe_ok'] is False for r in rows)}.", ""]

    # 1. endings
    out += ["## 1. Endings", "",
            "`finished`: the agent ended the step itself. `budget`: its token or call limit. `gave up`: length retries, format "
            "errors or the context. `clock`: the step timeout. A task × scaffold with fewer than half of its runs `finished` "
            "is not calibrated on prg.", "",
            "| task | step | scaffold | runs | finished | budget | gave up | clock | error | finished, per strategy ("
            + ", ".join(strategies) + ") | calibrated on prg |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    calibrated = set()
    for chain, step, _ in places:
        for sc in scaffolds:
            rs = at(rows, chain, step, scaffold=sc)
            if not rs:
                continue
            fin = sum(r["ending"] == "finished" for r in rs)
            if 2 * fin >= len(rs):
                calibrated.add((chain, step, sc))
            per = ", ".join(f"{sum(r['ending'] == 'finished' for r in rs if r['strategy'] == g)}/{sum(r['strategy'] == g for r in rs)}" for g in strategies)
            out.append(f"| {chain} | {step} | {sc} | {len(rs)} | " + " | ".join(str(sum(r["ending"] == e for r in rs)) for e in ("finished", "budget", "gave up", "clock", "error"))
                       + f" | {per} | {'yes' if (chain, step, sc) in calibrated else '**no**'} |")
    other = sorted({r["ending"] for r in rows} - {"finished", "budget", "gave up", "clock", "error"})
    if other:
        out += ["", "Other endings: " + ", ".join(f"{e} {sum(r['ending'] == e for r in rows)}" for e in other) + "."]
    exits = sorted({(r["agent_exit"] or "", r["exception"] or "") for r in rows if r["ending"] != "finished"})
    if exits:
        out += ["", "What ended the runs that did not finish (agent exit status / exception): "
                + "; ".join(f"{a or '–'} / {e or '–'}: {sum((r['agent_exit'] or '', r['exception'] or '') == (a, e) and r['ending'] != 'finished' for r in rows)}" for a, e in exits) + "."]
    out.append("")

    def kept(rs):
        return [r for r in rs if (r["chain"], r["step"], r["scaffold"]) in calibrated]

    # 2. floor and ceiling
    out += ["## 2. Floor and ceiling", "",
            "Strict pass over the runs of the calibrated scaffolds of a task; flagged at ≥ 0.9 (ceiling) or ≤ 0.1 (floor).", "",
            "| task | step | runs | strict pass | flag | " + " | ".join(f"{sc}: strict pass" for sc in scaffolds)
            + " | the step's own suite passed | an earlier suite broken |", "|---|---|---|---|---|" + "---|" * (len(scaffolds) + 2)]
    for chain, step, _ in places:
        rs = [r for r in kept(at(rows, chain, step)) if r["strict"] is not None]
        if not rs:
            out.append(f"| {chain} | {step} | 0 | – | not calibrated on prg |" + " – |" * (len(scaffolds) + 2))
            continue
        p = st.mean(r["strict"] for r in rs)
        flag = "**ceiling**" if p >= 0.9 else "**floor**" if p <= 0.1 else ""
        per = [(lambda q: f"{int(sum(x['strict'] for x in q))}/{len(q)}" if q else "not calibrated")([r for r in rs if r["scaffold"] == sc]) for sc in scaffolds]
        reg = [r["regression"] for r in rs if r["regression"] is not None]
        out.append(f"| {chain} | {step} | {len(rs)} | {int(sum(r['strict'] for r in rs))}/{len(rs)} = {p:.2f} | {flag} | " + " | ".join(per)
                   + f" | {int(sum(r['step_pass'] for r in rs))}/{len(rs)} | {int(sum(reg))}/{len(reg)} |")
    out.append("")

    # 3 + 4. spread, beside the same step inside whole chains
    out += ["## 3. Spread per layer, and 4. the same step inside whole chains on prg", "",
            "Cells are scaffold × strategy within a task (calibrated scaffolds only). `sd within`: the pooled sd of runs "
            "within a cell. `ICC`: ICC(1,1) over the cells, the share of the variance that lies between cells; with four "
            "runs in a cell it is a rough figure, and it is negative when cells differ less than runs of one cell do. "
            "`within share`: the within-cell share of the sum of squares. In-chain columns: the runs of the prg matrix "
            "(" + ", ".join(IN_CHAIN) + ") that reached the step, the same cells; there the inherited code is the run's own.", "",
            "| task | step | layer | runs | mean | cell means, min to max | sd within | ICC | within share | in chain: runs (earlier steps all passed) | mean | sd within | ICC | within share |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for chain, step, _ in places:
        here = kept(at(rows, chain, step))
        there = [r for r in at(side, chain, step) if any((chain, step, sc) in calibrated and r["scaffold"] == sc for sc in scaffolds)]
        if not here:
            continue
        for key, name, fmt in LAYERS:
            a, b = cells(here, key), cells(there, key)
            va, vb = [x for g in a for x in g], [x for g in b for x in g]
            if not va:
                continue
            ia, ib = icc(a), icc(b)
            means = [st.mean(g) for g in a]
            line = (f"| {chain} | {step} | {name} | {len(va)} | {num(st.mean(va), fmt)} | {num(min(means), fmt)} to {num(max(means), fmt)} | "
                    f"{num(ia[1], fmt)} | {num(ia[0])} | {num(ia[2])} | ")
            if vb:
                line += (f"{len(vb)} ({sum(bool(r['inherited_passed']) for r in there if r[key] is not None)}) | {num(st.mean(vb), fmt)} | "
                         f"{num(ib[1], fmt)} | {num(ib[0])} | {num(ib[2])} |")
            else:
                line += "– | – | – | – | – |"
            out.append(line)
    out += ["", "## Cell means (description; four runs a cell)", "",
            "| task | step | scaffold | strategy | runs | finished | strict pass | " + " | ".join(n for _, n, _ in LAYERS[1:]) + " |",
            "|---|---|---|---|---|---|---|" + "---|" * (len(LAYERS) - 1)]
    for chain, step, _ in places:
        for sc in scaffolds:
            if (chain, step, sc) not in calibrated:
                continue
            for g in strategies:
                rs = at(rows, chain, step, scaffold=sc, strategy=g)
                if not rs:
                    continue

                s = [r["strict"] for r in rs if r["strict"] is not None]
                out.append(f"| {chain} | {step} | {sc} | {g} | {len(rs)} | {sum(r['ending'] == 'finished' for r in rs)}/{len(rs)} | {int(sum(s))}/{len(s)} | "
                           + " | ".join(mean(rs, k, f) for k, _, f in LAYERS[1:]) + " |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
