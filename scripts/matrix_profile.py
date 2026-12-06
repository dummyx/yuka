"""Quality profile per configuration: every layer side by side at the end of a chain, for chain jobs
(`<experiment>__<scaffold>__<model>__<strategy>`, one agent does every step). Written 2026-11-23 for
configs/experiments/prg-matrix-quote-r1.yaml (and -r2), before that run; the statements tested are the ones there.
Extended the same day, before any of its cells was read, for configs/experiments/tsubame-matrix-quote.yaml: the
model is a factor (a configuration is scaffold x model x strategy) and gridcalc is read at `restructure`. With one
model and without gridcalc, as in the prg run, nothing below changes: the model is constant in every stratum and
statement 4 is not made.

Per chain run:
    hidden     steps passed strictly (reward 1) of the chain's steps; whether every step passed
    missed     share of the probe suite's behaviours the code misses at the chain's last probed step (PROBED); a run
               with no importable code at that step misses all of them. Chains without a probe suite: none.
    tests      share of the defect mutants of the reference at that step on which a test of the run fails that passes
               on the reference (0 for a run with no such test or no code there). Chains without mutants: none.
    static     size, function length, complexity, duplication and lint findings of the last workspace the run left
    cost       output tokens over the chain; steps that did not end normally

Tested (two-sided, 0.05, Holm over the statements made): (1) tdd against vanilla on `tests`, labels permuted within
model x scaffold x chain; (2) the strategies differ on `missed` (between-strategy sum of squares), permuted within
model x scaffold x chain; (3) the scaffolds differ on `missed`, permuted within model x strategy x chain; (4) with
two models, the models differ on `missed`, permuted within scaffold x strategy x chain. The rest is description.

cronspec got its probe suite on 2026-11-24, after tsubame-matrix-quote.yaml was submitted with its statements on the
four chains that had one. `--stated-chains` keeps the statements on those chains; the tables show every chain.

Workspace lost (rule added 2026-11-24, before any cell of prg-matrix-quote or tsubame-matrix-quote was read): Harbor's
download of a step's workspace can fail after the verifier has run (docs/tsubame.md, known issues: 4 of 24 txnledger
last steps of tsubame-strat-budget, 3 of them tdd). Such a run had code, and the hidden suite read it; only the copy is
missing. It is left out of `missed` and `tests` and counted in the report, instead of being read as a run with no code
that misses everything. `--lost-as-missed` gives the earlier reading. A step with no reward and no workspace is still a
run with no code there.

gridcalc: as in every gridcalc analysis so far (scripts/gridcalc_quality.py), only the checks of kind "behaviour"
count as behaviours; its validation and syntax checks are left out of `missed`.

    uv run python scripts/probe_steps.py jobs/prg-matrix-quote-r* --out analysis/prg-matrix-quote/probes.csv
    uv run python scripts/matrix_profile.py analysis/prg-matrix-quote/probes.csv \
        --experiment prg-matrix-quote-r1 prg-matrix-quote-r2 --out analysis/prg-matrix-quote/profile.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import random
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yuka.analysis import code

ROOT = Path(__file__).resolve().parent.parent
# last step with a probe suite and defect mutants
PROBED = {"ratelimit": "hardening", "txnledger": "persistence", "jpatch": "sequences", "gridcalc": "restructure",
          "cronspec": "zones"}
# chains read a second time at a later step, for description only: txnledger's suite reached `audit` on 2026-11-24,
# after the statements of prg-matrix-quote and tsubame-matrix-quote had named `persistence`
EXTRA = {"txnledger": "audit"}
STATIC = ["sloc", "function_length_mean", "cc_mean", "duplication_ratio", "ruff_violations"]
# `--chain-end`: runs made before a chain got its last step end at an earlier one (jpatch `merge`, txnledger `persistence`)
ENDS: dict[str, str] = {}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")
tests_left = _load("tests_left", ROOT / "scripts/tests_left.py")
gridcalc_quality = _load("gridcalc_quality", ROOT / "scripts/gridcalc_quality.py")


def chain_steps(chain: str) -> list[str]:
    order = json.loads((ROOT / "tasks/chains" / chain / "tests/suites.json").read_text())["order"]
    return order[:order.index(ENDS[chain]) + 1] if chain in ENDS else order


def n_behaviours(chain: str, step: str | None = None) -> int:
    step = step or PROBED[chain]
    checks, error = probe_steps.probe(chain, step, ROOT / "build/seeded/reference" / chain / step)
    assert not error, error
    if chain == "gridcalc":
        return len({"/".join(k.split("/")[:2]) for k in checks if gridcalc_quality.kind(k) == "behaviour"})
    return len({"/".join(k.split("/")[:2]) for k in checks if k not in probe_steps.TYPE_ONLY})


def behaviours_failed(chain: str, p: dict) -> int:
    """Behaviour groups a probe row fails."""
    if chain == "gridcalc":
        return len({"/".join(c.split("/")[:2]) for c in gridcalc_quality.failed(p) if gridcalc_quality.kind(c) == "behaviour"})
    return int(p["behaviours_failed"])


def defect_mutants(chain: str, step: str | None = None) -> list[Path]:
    step = step or PROBED[chain]
    reading = json.loads((ROOT / "scripts/seeded/equivalent.json").read_text())
    table = ROOT / "analysis/seeded" / f"mutants_{chain}.csv"      # ratelimit and txnledger share mutants.csv
    if not table.is_file():
        table = ROOT / "analysis/seeded/mutants.csv"
    ids = [r["id"] for r in csv.DictReader(table.open())
           if r.get("chain", chain) == chain and r["step"] == step and r["hidden_pass"] == "True"
           and f"{chain}/{step}/{r['id']}" not in reading]
    return [ROOT / "build/seeded/mutants" / chain / step / i for i in ids]


def tests_share(workspace: Path, chain: str, mutants: list[Path], step: str | None = None) -> float:
    tests = workspace / "tests"
    if not tests.is_dir():
        return 0.0
    ref = tests_left.run_tests(tests, ROOT / "build/seeded/reference" / chain / (step or PROBED[chain]), chain)
    valid = {t for t, ok in (ref or {}).items() if ok}
    if not valid:
        return 0.0
    hits = 0
    for m in mutants:
        res = tests_left.run_tests(tests, m, chain)
        hits += bool(res) and any(not res.get(t, True) for t in valid)
    return hits / len(mutants)


def workspace_lost(trial: Path, step: str) -> bool:
    """The verifier ran on the step's code, but the download of the workspace failed (a harness fault)."""
    d = trial / "steps" / step
    manifest = d / "artifacts" / "manifest.json"
    if not (d / "verifier" / "reward.json").is_file() or not manifest.is_file():
        return False
    return any(e.get("destination") == "artifacts/workspace" and e.get("status") == "failed"
               for e in json.loads(manifest.read_text()))


def permutation(rows: list[dict], key: str, label: str, strata: tuple[str, ...], groups: tuple[str, ...] | None = None,
                n: int = 20000, seed: int = 20261123) -> tuple[float, float]:
    """Statistic and two-sided p; `label` permuted within `strata`. Two groups: difference of means (first - second);
    otherwise the between-group sum of squares of the group means."""
    rs = [r for r in rows if r[key] is not None and (groups is None or r[label] in groups)]
    names = groups or tuple(sorted({r[label] for r in rs}))

    def stat(labels) -> float:
        means = []
        for g in names:
            v = [r[key] for r, lab in zip(rs, labels, strict=True) if lab == g]
            means.append((st.mean(v), len(v)) if v else (0.0, 0))
        if len(names) == 2:
            return means[0][0] - means[1][0]
        grand = st.mean(r[key] for r in rs)
        return sum(k * (m - grand) ** 2 for m, k in means)
    obs = stat([r[label] for r in rs])
    by: dict[tuple, list[int]] = {}
    for i, r in enumerate(rs):
        by.setdefault(tuple(r[s] for s in strata), []).append(i)
    rng, hits = random.Random(seed), 0
    for _ in range(n):
        labels = [None] * len(rs)
        for idx in by.values():
            perm = [rs[i][label] for i in idx]
            rng.shuffle(perm)
            for i, g in zip(idx, perm, strict=True):
                labels[i] = g
        hits += abs(stat(labels)) >= abs(obs) - 1e-12
    return obs, (hits + 1) / (n + 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path, help="probe_steps.py table of the chain jobs")
    ap.add_argument("--experiment", required=True, nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stated-chains", nargs="+", default=None,
                    help="chains the statements were made on (default: every chain with a probe suite); the tables show all")
    ap.add_argument("--chain-end", nargs="+", default=[], metavar="CHAIN=STEP",
                    help="for runs of an earlier form of a chain: its last step then; the chain is read and probed there")
    ap.add_argument("--lost-as-missed", action="store_true",
                    help="read a run whose workspace download failed after the verifier ran as missing every behaviour")
    ap.add_argument("--describe-only", action="store_true",
                    help="tables only, no tests (runs for which no statement was made before they were read)")
    args = ap.parse_args()
    for item in args.chain_end:
        chain, step = item.split("=")
        ENDS[chain] = PROBED[chain] = step
    probes = {(r["job"], r["trial"], r["step"]): r for r in csv.DictReader(args.probes.open())
              if r["experiment"] in args.experiment and not r["writer"]}
    total = {c: n_behaviours(c) for c in PROBED}
    mutants = {c: defect_mutants(c) for c in PROBED}
    total_x = {c: n_behaviours(c, s) for c, s in EXTRA.items()}
    mutants_x = {c: defect_mutants(c, s) for c, s in EXTRA.items()}
    trials = []
    for job in sorted(p for p in (ROOT / "jobs").iterdir() if p.is_dir() and p.name.split("__")[0] in args.experiment):
        _, scaffold, model, strategy = job.name.split("__")
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and (p / "result.json").is_file()):
            chain = trial.name.split("__")[0]
            if (ROOT / "tasks/chains" / chain).is_dir():
                trials.append((job.name, scaffold, model, strategy, chain, trial))

    def one(t) -> dict:
        job, scaffold, model, strategy, chain, trial = t
        steps = chain_steps(chain)
        passed = []
        for s in steps:
            f = trial / "steps" / s / "verifier" / "reward.json"
            passed.append(f.is_file() and float(json.loads(f.read_text()).get("reward") or 0) >= 1)
        res = json.loads((trial / "result.json").read_text())
        srs = res.get("step_results") or []
        endings = [(s.get("exception_info") or {}).get("exception_type") or "normal" for s in srs]
        row = {"job": job, "trial": trial.name, "scaffold": scaffold, "model": model, "strategy": strategy, "chain": chain,
               "steps": len(steps), "steps_passed": sum(passed), "all_pass": all(passed),
               "missed": None, "tests": None, "missed_last": None, "tests_last": None, "workspace_lost": False,
               "tokens": sum((s.get("agent_result") or {}).get("n_output_tokens") or 0 for s in srs),
               "abnormal_steps": sum(e != "normal" for e in endings) + (len(steps) - len(srs)),
               "endings": " ".join(sorted(e for e in endings if e != "normal"))}
        if chain in PROBED and workspace_lost(trial, PROBED[chain]) and not args.lost_as_missed:
            row["workspace_lost"] = True
        elif chain in PROBED:
            p = probes.get((job, trial.name, PROBED[chain]))
            row["missed"] = 1.0 if p is None or p["probe_error"] else behaviours_failed(chain, p) / total[chain]
            ws = trial / "steps" / PROBED[chain] / "artifacts" / "workspace"
            row["tests"] = tests_share(ws, chain, mutants[chain]) if ws.is_dir() else 0.0
        if chain in EXTRA and EXTRA[chain] in steps and not (workspace_lost(trial, EXTRA[chain]) and not args.lost_as_missed):
            p = probes.get((job, trial.name, EXTRA[chain]))
            row["missed_last"] = 1.0 if p is None or p["probe_error"] else behaviours_failed(chain, p) / total_x[chain]
            ws = trial / "steps" / EXTRA[chain] / "artifacts" / "workspace"
            row["tests_last"] = tests_share(ws, chain, mutants_x[chain], EXTRA[chain]) if ws.is_dir() else 0.0
        last = next((trial / "steps" / s / "artifacts" / "workspace" for s in reversed(steps)
                     if (trial / "steps" / s / "artifacts" / "workspace").is_dir()), None)
        m = code.compute(last, run_tools=True).as_dict() if last else {}
        for k in STATIC:
            row[k] = m.get(k)
        return row
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, trials))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.with_suffix(".csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def mean(rs, k, fmt="{:.2f}") -> str:
        v = [r[k] for r in rs if r[k] is not None]
        if not v:
            return "–"
        return fmt.format(st.mean(v)) + (f" ({st.stdev(v):.2f})" if len(v) > 1 and fmt == "{:.2f}" else "")

    def line(name: str, rs: list[dict]) -> str:
        return (f"| {name} | {len(rs)} | {sum(r['all_pass'] for r in rs)}/{len(rs)} | "
                f"{sum(r['steps_passed'] for r in rs)}/{sum(r['steps'] for r in rs)} | {mean(rs, 'missed')} | {mean(rs, 'tests')} | "
                f"{mean(rs, 'sloc', '{:.0f}')} | {mean(rs, 'function_length_mean', '{:.1f}')} | {mean(rs, 'cc_mean', '{:.1f}')} | "
                f"{mean(rs, 'duplication_ratio', '{:.3f}')} | {mean(rs, 'ruff_violations', '{:.1f}')} | "
                f"{st.mean(r['tokens'] for r in rs) / 1000:.0f} | {sum(r['abnormal_steps'] for r in rs)} |")
    head = ["| configuration | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | "
            "SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    scaffolds, strats = sorted({r["scaffold"] for r in rows}), sorted({r["strategy"] for r in rows})
    models = sorted({r["model"] for r in rows})
    chains = sorted({r["chain"] for r in rows})
    out = [f"# Quality profile per configuration: {' + '.join(args.experiment)}", "",
           f"{len(rows)} chain runs. Behaviours and mutants are read at "
           + ", ".join(f"{c} `{s}` ({total[c]} behaviours, {len(mutants[c])} mutants)" for c, s in PROBED.items())
           + "; chains without a probe suite (" + (", ".join(c for c in chains if c not in PROBED) or "none")
           + ") enter the hidden, static and cost columns only.", "",
           f"{sum(r['workspace_lost'] for r in rows)} runs whose workspace download failed after the verifier had run are left "
           "out of behaviours missed and tests: "
           + (", ".join(f"{r['scaffold']} {r['strategy']} {r['chain']}" for r in rows if r["workspace_lost"]) or "none") + ".",
           "", "## Every cell", "", *head]
    for mo in models:
        for sc in scaffolds:
            for g in strats:
                rs = [r for r in rows if r["model"] == mo and r["scaffold"] == sc and r["strategy"] == g]
                if rs:
                    out.append(line(f"{sc} × {mo} × {g}" if len(models) > 1 else f"{sc} × {g}", rs))
    out += ["", "## By factor", "", *head]
    if len(models) > 1:
        out += [line(mo, [r for r in rows if r["model"] == mo]) for mo in models]
    out += [line(sc, [r for r in rows if r["scaffold"] == sc]) for sc in scaffolds]
    out += [line(g, [r for r in rows if r["strategy"] == g]) for g in strats]
    out += ["", "## By chain", "", *head]
    out += [line(c, [r for r in rows if r["chain"] == c]) for c in chains]
    if len(models) > 1:
        out += ["", "## By model and chain", "", *head]
        out += [line(f"{mo} × {c}", rs) for mo in models for c in chains
                if (rs := [r for r in rows if r["model"] == mo and r["chain"] == c])]   # a model may lack a chain (a job that did not run)
        out += ["", "## By model and strategy", "", *head]
        out += [line(f"{mo} × {g}", rs) for mo in models for g in strats
                if (rs := [r for r in rows if r["model"] == mo and r["strategy"] == g])]

    extra = [r for r in rows if r["missed_last"] is not None]
    if extra:
        out += ["", "## Read again at the last step (description; not in the statements)", "",
                "; ".join(f"{c} at `{s}`: {total_x[c]} behaviours, {len(mutants_x[c])} mutants" for c, s in EXTRA.items()), "",
                "| configuration | chains | behaviours missed, share (sd) | mutants their tests detect, share (sd) |", "|---|---|---|---|"]
        for mo in models:
            for sc in scaffolds:
                for g in strats:
                    rs = [r for r in extra if r["model"] == mo and r["scaffold"] == sc and r["strategy"] == g]
                    if rs:
                        name = f"{sc} × {mo} × {g}" if len(models) > 1 else f"{sc} × {g}"
                        out.append(f"| {name} | {len(rs)} | {mean(rs, 'missed_last')} | {mean(rs, 'tests_last')} |")
    if args.describe_only:
        out += ["", "No statement was made on these runs before they were read; nothing is tested here."]
        args.out.write_text("\n".join(out) + "\n")
        print("\n".join(out))
        return
    tests = []
    all_rows = rows
    if args.stated_chains:
        rows = [r for r in rows if r["chain"] in args.stated_chains]
    if {"tdd", "vanilla"} <= set(strats):
        tests.append(("1. tdd's tests detect more mutants than vanilla's", "tdd − vanilla",
                      *permutation(rows, "tests", "strategy", ("model", "scaffold", "chain"), ("tdd", "vanilla")), True))
    if len(strats) > 2:
        tests.append(("2. the strategies differ in behaviours missed", "between-strategy sum of squares",
                      *permutation(rows, "missed", "strategy", ("model", "scaffold", "chain")), False))
    if len(scaffolds) == 2:
        tests.append(("3. the scaffolds differ in behaviours missed", f"{scaffolds[0]} − {scaffolds[1]}",
                      *permutation(rows, "missed", "scaffold", ("model", "strategy", "chain"), tuple(scaffolds)), False))
    if len(models) == 2:
        tests.append(("4. the models differ in behaviours missed", f"{models[0]} − {models[1]}",
                      *permutation(rows, "missed", "model", ("scaffold", "strategy", "chain"), tuple(models)), False))
    order = sorted(range(len(tests)), key=lambda i: tests[i][3])
    holm: dict[int, bool] = {}
    for rank, i in enumerate(order):
        holm[i] = tests[i][3] <= 0.05 / (len(tests) - rank) and all(holm[j] for j in order[:rank])
    out += ["", "## Tested", ""]
    if args.stated_chains:
        out += [f"On the chains the statements were made on ({', '.join(args.stated_chains)}): {len(rows)} of {len(all_rows)} chain runs.", ""]
    out += ["| statement | statistic | value | p | Holm at 0.05 |", "|---|---|---|---|---|"]
    for i, (label, what, value, p, directed) in enumerate(tests):
        verdict = "not shown" if not holm[i] else ("holds" if not directed or value > 0 else "opposite")
        out.append(f"| {label} | {what} | {value:+.3f} | {p:.4f} | {verdict} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
