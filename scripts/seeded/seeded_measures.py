"""Which measure sees a seeded behavioural defect? Probe suites and the agents' own tests on the surviving mutants.

Input: the mutants of `mutate.py` that pass the hidden suites (build/seeded/mutants/<chain>/<step>/<id>). For each:

    probe      the probe suites of the step and of every earlier step (scripts/probes/); the mutant is detected if a
               check fails that passes on the reference of the same step
    tests left for every stored code base of a strategy run whose own step passed its hidden suites: the tests in its
               `tests/` that pass on the reference of the same step are run on the mutant; detected if one fails

`scripts/seeded/equivalent.json` holds my reading of the survivors that are not plain defects: "equivalent" (no
behaviour changes), "open" (the changed behaviour is not fixed by the instruction), "arguable" (breaks a general
sentence only under a wide reading). Every survivor not listed there is counted as a defect.

    uv run python scripts/seeded/seeded_measures.py analysis/seeded/mutants.csv jobs/prg-strat-budget__* \
        jobs/tsubame-strat-budget__* --out analysis/seeded/survivors.csv
    uv run python scripts/seeded/seeded_measures.py analysis/seeded/mutants_gridcalc.csv \
        jobs/tsubame-strat-budget-gridcalc__* --out analysis/seeded/survivors_gridcalc.csv

The chains are the ones in the mutants file; the report is written next to `--out` (report.md, or report_<suffix>.md
when the output is survivors_<suffix>.csv).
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
BUILD = ROOT / "build/seeded"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")
tests_left = _load("tests_left", ROOT / "scripts/tests_left.py")
STEPS = dict(probe_steps.STEPS)        # narrowed in main() to the chains of the mutants file


def code_bases(jobs: list[Path]) -> dict[tuple[str, str], list[dict]]:
    """Per (chain, step): the workspaces of strategy runs whose step passed, with their strategy and scaffold."""
    out: dict[tuple[str, str], list[dict]] = {}
    for job in jobs:
        _, scaffold, _, strategy = job.name.split("__")
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and p.name.split("__")[0] in STEPS):
            chain = trial.name.split("__")[0]
            for step in STEPS[chain]:
                ws = trial / "steps" / step / "artifacts" / "workspace"
                reward = trial / "steps" / step / "verifier" / "reward.json"
                if not (ws / "tests").is_dir() or not reward.is_file() or json.loads(reward.read_text()).get("reward") != 1:
                    continue
                out.setdefault((chain, step), []).append({"id": f"{job.name}/{trial.name}", "strategy": strategy, "scaffold": scaffold, "tests": ws / "tests"})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mutants", type=Path)
    ap.add_argument("jobs", nargs="*", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    survivors = [r for r in csv.DictReader(args.mutants.open()) if r["hidden_pass"] == "True"]
    all_mutants = list(csv.DictReader(args.mutants.open()))
    for chain in [c for c in STEPS if c not in {m["chain"] for m in all_mutants}]:
        del STEPS[chain]
    reading = json.loads((ROOT / "scripts/seeded/equivalent.json").read_text()) if (ROOT / "scripts/seeded/equivalent.json").is_file() else {}
    bases = code_bases(args.jobs)

    ref_checks = {}
    for chain, steps in STEPS.items():
        for step in steps:
            checks, error = probe_steps.probe(chain, step, BUILD / "reference" / chain / step)
            assert not error, error
            ref_checks[chain, step] = {k for k, ok in checks.items() if ok}

    # the tests of each code base that pass on the reference of the same step
    def valid_tests(item) -> tuple[str, set[str]]:
        (chain, step), base = item
        res = tests_left.run_tests(base["tests"], BUILD / "reference" / chain / step, chain) or {}
        return base["id"] + "/" + step, {t for t, ok in res.items() if ok}
    with ThreadPoolExecutor(max_workers=6) as pool:
        valid = dict(pool.map(valid_tests, [(k, b) for k, bs in bases.items() for b in bs]))

    def one(r: dict) -> dict:
        chain, step = r["chain"], r["step"]
        ws = BUILD / "mutants" / chain / step / r["id"]
        checks, error = probe_steps.probe(chain, step, ws)
        failed = sorted(k for k in ref_checks[chain, step] if not checks.get(k, False))
        row = {**r, "probe_error": error or "", "probe_detects": bool(failed), "probe_checks_failed": len(failed),
               "probe_behaviours": " ".join(sorted({"/".join(k.split("/")[:2]) for k in failed}))}
        hits: dict[str, list[bool]] = {}
        for base in bases.get((chain, step), []):
            v = valid[base["id"] + "/" + step]
            res = tests_left.run_tests(base["tests"], ws, chain) if v else None
            hit = bool(res) and any(not res.get(t, True) for t in v)
            hits.setdefault(base["strategy"], []).append(hit)
        for g, h in sorted(hits.items()):
            row[f"tests_{g}"] = f"{sum(h)}/{len(h)}"
        row["tests_any"] = any(any(h) for h in hits.values())
        row["reading"] = reading.get(f"{chain}/{step}/{r['id']}", {}).get("reading", "")
        return row

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, survivors))
    fields = list(dict.fromkeys(k for r in rows for k in r))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    strategies = sorted({k[6:] for r in rows for k in r if k.startswith("tests_") and k != "tests_any"}, key=lambda g: (g != "vanilla", g))
    # the same change to code that later steps keep unchanged survives at every one of them: count it once too
    seen: dict[tuple, int] = {}
    for r in rows:
        key = (r["chain"], r["file"], r["operator"], r["detail"], r["before"])
        rank = sum(1 for q in rows if q["chain"] == r["chain"] and q["step"] == r["step"] and (q["chain"], q["file"], q["operator"], q["detail"], q["before"]) == key and q["id"] < r["id"])
        r["first"] = (key, rank) not in seen
        seen.setdefault((key, rank), 1)

    def share(rs, g):
        v = [int(a) / int(b) for r in rs for a, b in [r.get(f"tests_{g}", "0/0").split("/")] if int(b)]
        return f"{st.mean(v):.2f}" if v else "–"

    def table(title: str, keep) -> list[str]:
        t = [f"## {title}", "",
             "| chain | step | mutants | pass hidden | of these | probe detects | " + " | ".join(f"tests left, {g}" for g in strategies) + " | code bases |",
             "|" + "---|" * (7 + len(strategies))]
        tot = []
        for chain, steps in STEPS.items():
            for step in steps:
                rs = [r for r in rows if r["chain"] == chain and r["step"] == step]
                d = [r for r in rs if keep(r)]
                tot += d
                n = len([m for m in all_mutants if m["chain"] == chain and m["step"] == step])
                t.append(f"| {chain} | {step} | {n} | {len(rs)} | {len(d)} | {sum(r['probe_detects'] for r in d)}/{len(d)} | "
                         + " | ".join(share(d, g) for g in strategies) + f" | {len(bases.get((chain, step), []))} |")
        t.append(f"| all | | {len(all_mutants)} | {len(rows)} | {len(tot)} | {sum(r['probe_detects'] for r in tot)}/{len(tot)} | "
                 + " | ".join(share(tot, g) for g in strategies) + " | |")
        u = [r for r in tot if r["first"]]
        t += ["", f"Counting a change once (at the first step where it survives): {len(u)} changes, the probe detects {sum(r['probe_detects'] for r in u)}; "
              + ", ".join(f"{g} {share(u, g)}" for g in strategies) + ".", ""]
        return t

    out = ["# Seeded behavioural defects: which measure sees them", "",
           "One-change mutants of the reference at each step. `pass hidden` are the ones the hidden suites of the step",
           "cannot tell from the reference. My reading of each (`scripts/seeded/equivalent.json`): **defect** (breaks a",
           "sentence of the instruction), **arguable** (breaks a general sentence only under a wide reading), **open**",
           "(the instruction does not fix the behaviour), **equivalent** (no behaviour changes). Tests left: mean share of",
           "a strategy's code bases whose own tests (those that pass on the reference) fail on the mutant.", "",
           "Readings: " + ", ".join(f"{k} {sum((r['reading'] or 'defect') == k for r in rows)}" for k in ("defect", "arguable", "open", "equivalent")) + ".", ""]
    out += table("Defects", lambda r: not r["reading"])
    out += table("Arguable", lambda r: r["reading"] == "arguable")
    out += table("Open or equivalent (negative control: nothing should detect these)", lambda r: r["reading"] in ("open", "equivalent"))
    out += ["## Survivors", "", "| chain/step/id | where | change | probe | " + " | ".join(strategies) + " | reading |", "|" + "---|" * (5 + len(strategies))]
    for r in rows:
        change = f"`{r['before'].splitlines()[0][:60]}` → `{r['after'].splitlines()[0][:40]}`".replace("|", "\\|")
        out.append(f"| {r['chain']}/{r['step']}/{r['id']} | {Path(r['file']).name}:{r['line']} {r['operator']} | {change} | "
                   f"{r['probe_behaviours'] or '–'} | " + " | ".join(r.get(f"tests_{g}", "–") for g in strategies) + f" | {r['reading'] or 'defect'} |")
    name = "report.md" if args.out.stem == "survivors" else args.out.stem.replace("survivors", "report") + ".md"
    (args.out.parent / name).write_text("\n".join(out) + "\n")
    print("\n".join(out[:out.index("## Survivors")]))


if __name__ == "__main__":
    main()
