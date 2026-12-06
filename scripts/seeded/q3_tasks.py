"""Matched hand-off pairs (prg-q3): the same next step on inherited states that differ in ONE controlled property.

Every task is a one-step hand-off under the current protocol (hand-off note, earlier requests quoted, earlier hidden
suites kept as regression checks; `/app` a git repository with the skeleton as its baseline commit). What is
inherited is a code base, with or without a test suite that an earlier agent run left behind:

    code     clean   the reference after the boundary step
             lat     the reference with seeded latent defects: the hidden suite of the inherited step passes, a
                     sentence of its instruction is broken (scripts/seeded/variants.py shows each change as text).
                     ratelimit: `lat1`. txnledger: the two defects `lat2` adds to `lat1` (an account name stored
                     without its blanks, int amounts converted through float); the only suite that passes on the
                     txnledger reference detects `lat1` itself, and an inherited state with a failing test is another
                     experiment
             dup     duplicated logic at identical behaviour (`dup2`)                          txnledger only
             pad     SIZE CONTROL for dup: clean extra code of about that size (`pad2`)        txnledger only
             b1..b6  jpatch only: agent-written code after `merge`, unchanged, from the six Terminus-2 runs of the
                     prg matrix that had no tests of their own and then broke earlier behaviour at `sequences`
                     (q3_suites.regression_bases; the rule reads runs that were read before, E42 and E48)
    tests    n       none beyond the skeleton's import test, which is what a vanilla run leaves (in the prg matrix
                     16 of 16 vanilla runs on ratelimit, 5 of 5 Terminus-2 vanilla runs on jpatch)
             s       a strong suite: a whole tests/ directory of an earlier run, nothing in it edited

    ratelimit  bucket -> keyed        {clean, lat} x {n, s}
    txnledger  core   -> currency     {clean, lat} x {n, s}, and dup-n, pad-n
    jpatch     merge  -> sequences    {clean, b1 .. b6} x {n, s}

Choice of the strong suite, written before any hand-off run exists (table: scripts/seeded/q3_suites.py):
    valid      at least MIN_CASES cases, every one passing on the clean reference, run as they are (no import shim)
    eligible   valid, and every case passes on the code it is to be inherited with: for ratelimit and txnledger on
               both `clean` and `lat` (one suite per chain), for jpatch on that base (one suite per base)
    strong     the eligible suite with the highest mutation score (ties: more cases, then the run's name)
So nothing in an inherited state is failing. A weak-but-real suite as a third arm does not exist in these runs: a run
leaves either the import test or a suite that detects most mutants (analysis/q3/suites.csv).

    uv run python scripts/seeded/variants.py --out analysis/seeded/variants.csv          # the seeded variants
    uv run python scripts/seeded/q3_suites.py --out analysis/q3/suites.csv               # score the candidates
    uv run python scripts/seeded/q3_suites.py --out analysis/q3/suites.csv --add-bases
    uv run python scripts/seeded/q3_tasks.py --suites analysis/q3/suites.csv --tasks tasks/derived/prg-q3
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))

from yuka.handoff import _strip_none, _write_derived_task, snapshot_hash  # noqa: E402
from yuka.tasks import run_hidden_suite  # noqa: E402
from yuka.util import read_toml, write_json, write_toml  # noqa: E402


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


suites = _load("q3_suites", ROOT / "scripts/seeded/q3_suites.py")
mutate, tests_left, BOUNDARY = suites.mutate, suites.tests_left, suites.BOUNDARY
probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")
variants = _load("variants", ROOT / "scripts/seeded/variants.py")
MIN_CASES = 5
BASES = {f"b{i + 1}": b for i, b in enumerate(suites.regression_bases())}
assert len(BASES) == 6, BASES
ARMS = {"ratelimit": [(c, t) for c in ("clean", "lat") for t in "ns"],
        "txnledger": [(c, t) for c in ("clean", "lat") for t in "ns"] + [("dup", "n"), ("pad", "n")],
        "jpatch": [(c, t) for c in ["clean", *BASES] for t in "ns"]}
STOCK = {("ratelimit", "lat"): "lat1", ("txnledger", "dup"): "dup2", ("txnledger", "pad"): "pad2"}
T_LAT_B = variants.T_LAT2[len(variants.T_LAT1):]        # txnledger `lat`: what lat2 adds to lat1


def code_workspace(chain: str, code: str) -> Path:
    """The inherited code base, without tests of its own beyond what it came with."""
    if code == "clean":
        return suites.variant_workspace(chain, "clean")
    if code in BASES:
        return suites.base_workspace(BASES[code])
    if (chain, code) in STOCK:
        return suites.variant_workspace(chain, STOCK[(chain, code)])
    assert (chain, code) == ("txnledger", "lat")
    ws = suites.BUILD / "q3" / "variants" / chain / "lat"
    shutil.rmtree(ws, ignore_errors=True)
    shutil.copytree(suites.variant_workspace(chain, "clean"), ws, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    path = ws / variants.FILE[chain]
    source = path.read_text()
    for old, new in T_LAT_B:
        assert old in source, f"txnledger/lat: text to replace not found: {old[:60]!r}"
        source = source.replace(old, new)
    compile(source, str(path), "exec")
    path.write_text(source)
    return ws


def tests_dir(suite_id: str, chain: str) -> Path:
    job, trial = suite_id.split("/")
    return ROOT / "jobs" / job / trial / "steps" / BOUNDARY[chain][0] / "artifacts" / "workspace" / "tests"


def passes(suite_id: str, chain: str, code: str) -> bool:
    res = tests_left.run_tests(tests_dir(suite_id, chain), code_workspace(chain, code), chain, shim=False)
    return bool(res) and all(res.values())


def choose(rows: list[dict], chain: str, codes: list[str]) -> tuple[dict, int]:
    """The strong suite for the code bases in `codes` (see the module text)."""
    valid = [r for r in rows if r["chain"] == chain and r["mutation_score"] != "" and int(r["cases"]) >= MIN_CASES and int(r["fail_clean"]) == 0]
    ranked = sorted(valid, key=lambda r: (-float(r["mutation_score"]), -int(r["cases"]), r["id"]))
    eligible = [r for r in ranked if all(passes(r["id"], chain, c) for c in codes)]
    assert eligible, f"{chain} {codes}: no eligible suite among {len(valid)} valid ones"
    return eligible[0], len(eligible)


def workspace(chain: str, code: str, suite: dict | None, dst: Path) -> Path:
    shutil.copytree(code_workspace(chain, code), dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".ruff_cache", ".git", "*.pyc"))
    if suite is not None:
        shutil.rmtree(dst / "tests")
        shutil.copytree(tests_dir(suite["id"], chain), dst / "tests", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"))
    return dst


def write_task(chain: str, code: str, tests: str, snap: Path, out: Path, suite: dict | None) -> dict:
    prev, step = BOUNDARY[chain]
    chain_dir = ROOT / "tasks/chains" / chain
    all_steps = mutate.STEPS[chain]
    idx = all_steps.index(step)
    task = f"{chain}__from-{prev}__q3-{code}-{tests}"
    assert "." not in task[:32]
    dst = out / task
    shutil.rmtree(dst, ignore_errors=True)
    _write_derived_task(chain_dir, dst, [step], snap, add_note=True, quote_steps=all_steps)
    keep = set(all_steps[: idx + 1])
    for tdir in (dst / "tests" / "suites").iterdir():
        if tdir.is_dir() and tdir.name not in keep:
            shutil.rmtree(tdir)
    order = json.loads((dst / "tests" / "suites.json").read_text())
    order["order"] = [s for s in order["order"] if s in keep]
    (dst / "tests" / "suites.json").write_text(json.dumps(order) + "\n")
    label = f"q3-{code}-{tests}"
    handoff = {"chain": chain, "boundary": idx, "predecessor_steps": all_steps[:idx], "successor_steps": [step],
               "predecessor": {"job_name": "q3", "trial_name": f"{chain}__{label}", "agent": "seeded", "model": None, "strategy": None,
                               "label": label, "steps": all_steps[:idx],
                               "rewards": {s: {"reward": 1.0, "step_pass": 1.0} for s in all_steps[:idx]}},
               "snapshot_source": f"scripts/seeded/q3_tasks.py {chain} {code} {tests}", "snapshot_hash": snapshot_hash(snap),
               "quotes_earlier": True,
               "q3": {"code": "base" if code in BASES else code, "variant": code, "tests": tests, "base_run": BASES.get(code),
                      "suite": suite["id"] if suite else None, "suite_cases": int(suite["cases"]) if suite else None,
                      "suite_mutation_score": float(suite["mutation_score"]) if suite else None}}
    cfg = read_toml(dst / "task.toml")
    cfg.setdefault("metadata", {})["yuka_handoff"] = _strip_none(json.loads(json.dumps(handoff)))
    cfg["metadata"]["yuka_kind"] = "derived"
    cfg["metadata"]["yuka_steps"] = [step]
    cfg["task"]["name"] = f"yuka/{task}"
    cfg["task"]["description"] = f"Matched hand-off pair (prg-q3): '{step}' on '{chain}' after '{prev}', inherited code {code}, inherited tests {tests}."
    write_toml(dst / "task.toml", cfg)
    write_json(dst / "handoff.json", handoff)
    return {"task": task, "path": str(dst.relative_to(ROOT)), **handoff}


def check(chain: str, code: str, tests: str, snap: Path, task_dir: Path, clean_failed: set[str]) -> dict:
    """What is true of the inherited state, checked here and not assumed: hidden suites, probe checks, its own tests."""
    prev, step = BOUNDARY[chain]
    name = f"{chain} {code}-{tests}"
    hidden = mutate.hidden(chain, prev, snap)
    checks, error = probe_steps.probe(chain, prev, snap)
    assert not error, f"{name}: {error}"
    failed = {k for k, ok in checks.items() if not ok} - clean_failed
    own = tests_left.run_tests(snap / "tests", snap, chain, shim=False) or {}
    assert hidden, f"{name}: the inherited code fails the hidden suite of {prev}"
    if code not in BASES:       # agent-written bases are taken as they are; what they miss is recorded, not required
        assert bool(failed) == (code == "lat"), f"{name}: probe checks failing beyond the reference's = {sorted(failed)[:5]}"
    assert own and all(own.values()), f"{name}: inherited tests failing = {[t for t, ok in own.items() if not ok][:5]}"
    assert (len(own) >= MIN_CASES) == (tests == "s"), f"{name}: {len(own)} inherited test cases"
    # the swap script, as in the container: skeleton + workdir, then setup.sh; the result must be the snapshot
    with tempfile.TemporaryDirectory() as tmp:
        sim = Path(tmp) / "app"
        shutil.copytree(task_dir / "environment" / "repo", sim)
        (sim / ".git").mkdir()
        shutil.copytree(task_dir / "steps" / step / "workdir", sim, dirs_exist_ok=True)
        subprocess.run(["bash", str(sim / "setup.sh")], check=True)
        assert (sim / ".git").is_dir() and not (sim / "setup.sh").exists() and not (sim / ".yuka_handoff").exists()
        shutil.rmtree(sim / ".git")
        assert snapshot_hash(sim) == snapshot_hash(snap), f"{name}: the swapped workspace differs from the snapshot"
        before = run_hidden_suite(task_dir, step, sim, Path(tmp) / "out")
    instr = (task_dir / "steps" / step / "instruction.md").read_text()
    assert "For reference, th" in instr and "another developer" in instr, f"{name}: note or quote missing"
    assert before["step_pass"] == 0 and before["regression_pass_frac"] == 1.0, f"{name}: before the step {before}"
    return {"chain": chain, "code": code, "tests": tests, "hidden_pass_inherited": hidden, "probe_checks_failing": len(failed),
            "probe_behaviours": " ".join(sorted({"/".join(k.split("/")[:2]) for k in failed})), "own_test_cases": len(own)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suites", type=Path, required=True)
    ap.add_argument("--tasks", type=Path, required=True)
    args = ap.parse_args()
    rows = list(csv.DictReader(args.suites.open()))
    out = args.tasks.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    index, table = [], []
    for chain, arms in ARMS.items():
        codes = list(dict.fromkeys(c for c, t in arms if t == "s"))
        groups = [[c] for c in codes] if chain == "jpatch" else [codes]      # jpatch: one suite per base
        strong = {}
        for group in groups:
            suite, n = choose(rows, chain, group)
            for c in group:
                strong[c] = suite
            print(f"{chain} {'+'.join(group)}: strong suite {suite['id']} ({suite['strategy']}, {suite['scaffold']}): {suite['cases']} cases, "
                  f"{suite['lines']} lines, mutation score {float(suite['mutation_score']):.2f}  [{n} eligible]")
        ref_checks, error = probe_steps.probe(chain, BOUNDARY[chain][0], suites.variant_workspace(chain, "clean"))
        assert not error, error
        clean_failed = {k for k, ok in ref_checks.items() if not ok}
        for code, tests in arms:
            suite = strong[code] if tests == "s" else None
            with tempfile.TemporaryDirectory() as tmp:
                snap = workspace(chain, code, suite, Path(tmp) / "ws")
                meta = write_task(chain, code, tests, snap, out, suite)
                row = check(chain, code, tests, snap, out / meta["task"], clean_failed)
            index.append(meta)
            table.append({**row, "task": meta["task"], "suite": meta["q3"]["suite"] or "", "suite_mutation_score": meta["q3"]["suite_mutation_score"] or "",
                          "base_run": meta["q3"]["base_run"] or "", "snapshot_hash": meta["snapshot_hash"]})
    write_json(out / "index.json", index)
    metric = ROOT / "tasks/chains/metric.py"
    if metric.is_file():
        shutil.copy2(metric, out / "metric.py")
    with (args.suites.parent / "tasks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    for r in table:
        print(f"{r['task']:38s} hidden {r['hidden_pass_inherited']}  probe checks failing beyond the reference's {r['probe_checks_failing']:3d} "
              f"{('(' + r['probe_behaviours'] + ')') if r['probe_behaviours'] else '':40s} own test cases {r['own_test_cases']:3d}")
    print(f"{len(table)} tasks -> {out}; table {args.suites.parent / 'tasks.csv'}")


if __name__ == "__main__":
    main()
