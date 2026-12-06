"""Candidate inherited test suites for the matched hand-off pairs (prg-q3): score what earlier runs left behind.

A candidate is the `tests/` directory an agent left at the boundary step of a whole-chain run of the prg matrix
(rounds 1 to 4, read on 2026-11-24 and 2026-11-26: E42, E48), in a run whose every step up to the boundary was
rewarded 1. For every candidate this script records

    cases, lines        test cases collected on the clean reference, lines of Python under tests/
    fail_<variant>      test cases that fail or error on each code variant the suite may be paired with, run as they
                        are (no import shim): a suite is ELIGIBLE only if it has cases and none fails on any of them
    mutation_score      share of the one-change mutants of the reference at the boundary step (all operators of
                        mutate.py, the ones read as equivalent left out) on which at least one case fails

Nothing here looks at a hand-off run: none exists when this is run. `q3_tasks.py` picks the suites from the table by
a rule written there.

    uv run python scripts/seeded/q3_suites.py --out analysis/q3/suites.csv
"""
from __future__ import annotations

import argparse
import ast
import csv
import importlib.util
import json
import random
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


mutate = _load("mutate", ROOT / "scripts/seeded/mutate.py")
tests_left = _load("tests_left", ROOT / "scripts/tests_left.py")
BUILD = ROOT / "build/seeded"
# chain: (the step the inherited code ends at, the step the successor does)
BOUNDARY = {"ratelimit": ("bucket", "keyed"), "txnledger": ("core", "currency"), "jpatch": ("merge", "sequences")}
# code variants a suite may be paired with (scripts/seeded/variants.py); jpatch has the clean reference only
PAIRED = {"ratelimit": ["clean", "lat1", "lat2"], "txnledger": ["clean", "lat1", "lat2"], "jpatch": ["clean"]}
SOURCES = [f"prg-matrix-quote-r{r}__*" for r in "1234"]
MUTANT_SAMPLE = 120          # mutants scored per chain; a fixed random sample where the step has more
SEED = 20261201


def clean_workspace(chain: str) -> Path:
    """The reference after the boundary step (for ratelimit and txnledger this is variants.py's `clean`)."""
    ws = BUILD / "q3" / "clean" / chain
    if not ws.is_dir():
        ws.parent.mkdir(parents=True, exist_ok=True)
        mutate.reference(chain, BOUNDARY[chain][0], ws)
    return ws


def regression_bases() -> list[str]:
    """Agent-written jpatch code for the regression arm, by a rule on runs read before (E42, E48): every Terminus-2
    run of the prg matrix that passed `apply`, `diff` and `merge` strictly, had no test of its own at `merge` (tests/
    holds the skeleton's import test and nothing else), and whose `sequences` step then broke an earlier hidden suite."""
    skeleton = sorted(p.name for p in (ROOT / "tasks/chains/jpatch/environment/repo/tests").glob("*.py"))
    out = []
    for job in sorted(p for g in SOURCES for p in (ROOT / "jobs").glob(g) if "__terminus2__" in p.name):
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and p.name.split("__")[0] == "jpatch"):
            def reward(step: str) -> dict:
                f = trial / "steps" / step / "verifier" / "reward.json"
                return json.loads(f.read_text()) if f.is_file() else {}
            ws = trial / "steps" / "merge" / "artifacts" / "workspace"
            if not all(reward(s).get("reward") == 1 for s in ("apply", "diff", "merge")) or not (ws / "jpatch").is_dir():
                continue
            own = sorted(p.name for p in (ws / "tests").rglob("*.py")) if (ws / "tests").is_dir() else []
            last = reward("sequences")
            if own == skeleton and last.get("regression_pass_frac") is not None and last["regression_pass_frac"] < 1:
                out.append(f"{job.name}/{trial.name}")
    return out


def base_workspace(base_id: str) -> Path:
    job, trial = base_id.split("/")
    return ROOT / "jobs" / job / trial / "steps" / "merge" / "artifacts" / "workspace"


def variant_workspace(chain: str, variant: str) -> Path:
    if variant == "clean":
        return clean_workspace(chain)
    if "/" in variant:
        return base_workspace(variant)
    ws = BUILD / "variants" / chain / variant
    assert ws.is_dir(), f"{ws} is missing: run scripts/seeded/variants.py first"
    return ws


def all_mutants(chain: str) -> list[Path]:
    """Every one-change mutant of the reference at the boundary step that is not read as equivalent, as workspaces."""
    step = BOUNDARY[chain][0]
    reading = json.loads((ROOT / "scripts/seeded/equivalent.json").read_text())
    ref = clean_workspace(chain)
    out_dir = BUILD / "q3" / "mutants" / chain
    jobs, n = [], 0
    for path in sorted((ref / mutate.PACKAGE[chain]).glob("*.py")):
        tree = ast.parse(path.read_text())
        for index, operator, detail in mutate.sites(tree):
            n += 1
            mid = f"m{n:03d}"
            if reading.get(f"{chain}/{step}/{mid}", {}).get("reading") == "equivalent":
                continue
            jobs.append((mid, path.relative_to(ref), tree, index, operator, detail))
    rng = random.Random(SEED)
    if len(jobs) > MUTANT_SAMPLE:
        jobs = sorted(rng.sample(jobs, MUTANT_SAMPLE))
    out = []
    for mid, rel, tree, index, operator, detail in jobs:
        ws = out_dir / mid
        if not ws.is_dir():
            new, *_ = mutate.mutate(tree, index, operator, detail)
            try:
                source = ast.unparse(new) + "\n"
                compile(source, str(rel), "exec")
            except Exception:  # noqa: BLE001 - a mutant that does not compile is no mutant
                continue
            shutil.copytree(ref, ws, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            (ws / rel).write_text(source)
        out.append(ws)
    return out


def candidates(chain: str) -> list[dict]:
    steps = mutate.STEPS[chain]
    upto = steps[: steps.index(BOUNDARY[chain][0]) + 1]
    out = []
    for job in sorted(p for g in SOURCES for p in (ROOT / "jobs").glob(g)):
        _, scaffold, _, strategy = job.name.split("__")
        for trial in sorted(p for p in job.iterdir() if p.is_dir() and p.name.split("__")[0] == chain):
            rewards = []
            for s in upto:
                f = trial / "steps" / s / "verifier" / "reward.json"
                rewards.append(f.is_file() and json.loads(f.read_text()).get("reward") == 1)
            tests = trial / "steps" / upto[-1] / "artifacts" / "workspace" / "tests"
            if all(rewards) and tests.is_dir():
                out.append({"chain": chain, "id": f"{job.name}/{trial.name}", "strategy": strategy, "scaffold": scaffold, "tests": tests})
    return out


def score(c: dict, mutants: list[Path]) -> dict:
    chain, tests = c["chain"], c["tests"]
    row = {k: c[k] for k in ("chain", "id", "strategy", "scaffold")}
    row["lines"] = sum(len(p.read_text(errors="replace").splitlines()) for p in tests.rglob("*.py"))
    res = {v: tests_left.run_tests(tests, variant_workspace(chain, v), chain, shim=False) for v in PAIRED[chain]}
    clean = res["clean"] or {}
    row["cases"] = len(clean)
    for v in PAIRED[chain]:
        row[f"fail_{v}"] = sum(not ok for ok in (res[v] or {}).values()) if res[v] is not None else -1
    row["eligible_clean"] = bool(clean) and row["fail_clean"] == 0
    if row["eligible_clean"]:
        kills = 0
        for m in mutants:
            r = tests_left.run_tests(tests, m, chain, shim=False)
            kills += r is None or any(not ok for ok in r.values())      # a mutant that hangs or breaks collection is detected
        row["mutation_score"] = round(kills / len(mutants), 4)
    else:
        row["mutation_score"] = ""
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--chain", action="append", choices=list(BOUNDARY))
    ap.add_argument("--add-bases", action="store_true",
                    help="add to an existing table, for jpatch, the cases failing on each agent-written base (fail_b1 ...)")
    args = ap.parse_args()
    if args.add_bases:
        rows = list(csv.DictReader(args.out.open()))
        bases = regression_bases()
        print("jpatch bases:", *[f"b{i + 1} = {b}" for i, b in enumerate(bases)], sep="\n  ")

        def on_bases(r: dict) -> dict:
            if r["chain"] != "jpatch":
                return r
            job, trial = r["id"].split("/")
            tests = ROOT / "jobs" / job / trial / "steps" / "merge" / "artifacts" / "workspace" / "tests"
            for i, b in enumerate(bases):
                res = tests_left.run_tests(tests, base_workspace(b), "jpatch", shim=False)
                r[f"fail_b{i + 1}"] = sum(not ok for ok in res.values()) if res is not None else -1
            return r
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(on_bases, rows))
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with args.out.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        (args.out.parent / "bases.json").write_text(json.dumps({f"b{i + 1}": b for i, b in enumerate(bases)}, indent=2) + "\n")
        return
    rows = []
    for chain in args.chain or list(BOUNDARY):
        mutants = all_mutants(chain)
        cands = candidates(chain)
        print(f"{chain}: {len(cands)} candidates, {len(mutants)} mutants at `{BOUNDARY[chain][0]}`", flush=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows += list(pool.map(lambda c: score(c, mutants), cands))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} candidates -> {args.out}")


if __name__ == "__main__":
    main()
