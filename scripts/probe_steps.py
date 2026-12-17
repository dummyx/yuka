"""Run the probe suites on the code after every step of stored runs (ratelimit, txnledger, gridcalc, jpatch).

For each trial of the given job directories and each step that left a workspace, the checks of that step and of all
earlier steps are run (scripts/probes/), like the hidden suites, and one row is written with what the hidden suite
said and which checks failed, split into checks of the step just done ("own") and of earlier steps ("earlier").
A job is either a chain job (`<experiment>__<scaffold>__<model>__<strategy>`, one agent does every step) or a
hand-off job over derived tasks (the first step was written by the predecessor named in the task).

    uv run python scripts/probe_steps.py jobs/tsubame-strat-budget__* build/probe-jobs/prg-size2-succ-* --out analysis/quality-steps/probes.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "scripts/probes"
STEPS = {"ratelimit": ["bucket", "keyed", "hardening"], "txnledger": ["core", "currency", "persistence", "audit"],
         "gridcalc": ["formulas", "recalc", "restructure"], "jpatch": ["apply", "diff", "merge", "sequences"],
         "cronspec": ["parse", "schedule", "zones"]}
FIRST = {"ratelimit": P / "probe_ratelimit_bucket.py", "txnledger": P / "probe_txnledger_core.py"}
LATER = {"ratelimit": P / "probe_ratelimit_later.py", "txnledger": P / "probe_txnledger_later.py"}
AUDIT = P / "probe_txnledger_audit.py"      # txnledger `audit`: its own checks, after those of the earlier steps
# checks of `persistence` that compare the saved document with that step's exact key set; `audit` adds keys to it
SUPERSEDED_AT_AUDIT = {"persistence/save/layout", "persistence/save/empty"}
SINGLE = {"gridcalc": P / "probe_gridcalc.py", "jpatch": P / "probe_jpatch.py", "cronspec": P / "probe_cronspec.py"}      # one script for every step: <workspace> <step>
# checks that are not counted as faults: the bug the txnledger chain plants until `persistence` fixes it, and the
# int-for-float return of TokenBucket.tokens (a type, not a behaviour)
PLANTED = "core/limit0/history_limit_zero_is_empty"
TYPE_ONLY = {"bucket/start/float"}


def run(script: Path, *args: str) -> dict:
    try:
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        p = subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True, timeout=600, env=env)
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as exc:  # noqa: BLE001
        return {"checks": {}, "error": f"{type(exc).__name__}: {exc}"}


def probe(chain: str, step: str, workspace: Path) -> tuple[dict[str, bool], str | None]:
    """All checks for the code after `step`, each named `<step it belongs to>/<behaviour>/<case>`."""
    if chain in SINGLE:
        res = run(SINGLE[chain], str(workspace), step)
        return res["checks"], res["error"]
    first, pos = STEPS[chain][0], STEPS[chain].index(step)
    args = [str(workspace)] + (["later"] if chain == "txnledger" and pos > 0 else [])
    res = run(FIRST[chain], *args)
    checks = {f"{first}/{k}": v for k, v in res["checks"].items()}
    error = res["error"]
    if pos > 0:
        res = run(LATER[chain], str(workspace), "persistence" if step == "audit" else step)
        checks.update(res["checks"])
        error = error or res["error"]
    if step == "audit":
        res = run(AUDIT, str(workspace))
        checks = {k: v for k, v in checks.items() if k not in SUPERSEDED_AT_AUDIT}
        checks.update(res["checks"])
        error = error or res["error"]
    return checks, error


def rows_for(job: Path) -> list[dict]:
    experiment, scaffold, model, strategy = job.name.split("__")
    out = []
    for trial in sorted(p for p in job.iterdir() if p.is_dir() and p.name.split("__")[0] in STEPS):
        chain = trial.name.split("__")[0]
        task = Path(json.loads((trial / "config.json").read_text())["task"]["path"]).name
        writer = ""
        if "__from-" in task:                      # derived task: <chain>__from-<step>__<predecessor label>__<id>
            writer = task.split("__")[2]
        for pos, step in enumerate(STEPS[chain]):
            workspace = trial / "steps" / step / "artifacts" / "workspace"
            reward = trial / "steps" / step / "verifier" / "reward.json"
            if not workspace.is_dir() or not any(workspace.iterdir()) or not reward.is_file():
                continue
            r = json.loads(reward.read_text())
            checks, error = probe(chain, step, workspace)
            failed = sorted(k for k, ok in checks.items() if not ok)
            planted_open = pos < 2 and chain == "txnledger"   # until `persistence` the planted bug is not a fault
            faults = [k for k in failed if k not in TYPE_ONLY and not (planted_open and k == PLANTED)]
            behaviours = sorted({"/".join(k.split("/")[:2]) for k in faults})
            out.append({
                "job": job.name, "experiment": experiment, "scaffold": scaffold, "model": model, "strategy": strategy,
                "trial": trial.name, "task": task, "writer": writer, "chain": chain, "step": step, "pos": pos,
                "hidden_reward": r.get("reward"), "hidden_step_pass": r.get("step_pass"),
                "hidden_missed": (r["tests_total"] - r["tests_passed"]) if r.get("tests_total") else "",
                "probe_error": error or "", "checks": len(checks), "failed": len(failed),
                "faults": len(faults), "behaviours_failed": len(behaviours),
                "own_behaviours_failed": sum(b.startswith(step + "/") for b in behaviours),
                "earlier_behaviours_failed": sum(not b.startswith(step + "/") for b in behaviours),
                "planted_bug": (PLANTED in failed) if chain == "txnledger" else "",
                "type_only": " ".join(k for k in failed if k in TYPE_ONLY),
                "failed_behaviours": " ".join(behaviours), "failed_checks": " ".join(k for k in faults if "model/" not in k),
            })
    return out


def report(rows: list[dict], known: Path | None) -> str:
    """Three tables: chain jobs by strategy; hand-off jobs by writer and maintainer; survival of inherited faults."""
    def passed(r):
        return float(r["hidden_reward"] or 0) >= 1 and not r["probe_error"]

    def cell(rs):
        p = [r for r in rs if passed(r)]
        return f"{len(p)}/{len(rs)}", f"{sum(int(r['behaviours_failed']) > 0 for r in p)}/{len(p)}"

    def size(label: str) -> str:
        return "human" if label == "human" else ("9B" if "9b" in label else "27B")
    out = ["# Probe suites on the code after every step", "",
           "Per cell: runs whose hidden suites passed (strict) / runs, then how many of those still fail a probe check",
           "(a fault). The int-for-float return and, before `persistence`, the planted `limit=0` bug are not counted.", ""]
    chain_rows = [r for r in rows if not r["writer"]]
    if chain_rows:
        strategies = sorted({r["strategy"] for r in chain_rows}, key=lambda g: (g != "vanilla", g))
        out += ["## One agent does every step, by strategy", "",
                "| chain | step | " + " | ".join(f"{g}: passed | {g}: fault" for g in strategies) + " |", "|" + "---|" * (2 + 2 * len(strategies))]
        for chain, steps in STEPS.items():
            for step in steps:
                cells = [x for g in strategies for x in cell([r for r in chain_rows if r["chain"] == chain and r["step"] == step and r["strategy"] == g])]
                out.append(f"| {chain} | {step} | " + " | ".join(cells) + " |")
        out.append("")
    ho = [r for r in rows if r["writer"]]
    if ho:
        out += ["## Hand-offs: who wrote the first step, who did the later ones", "",
                "| maintainer | chain | step | human code: passed | fault | 27B code: passed | fault | 9B code: passed | fault |", "|---|---|---|---|---|---|---|---|---|"]
        for m in ("27B", "9B"):
            for chain, steps in STEPS.items():
                for step in steps[1:]:
                    rs = [r for r in ho if size(r["model"]) == m and r["chain"] == chain and r["step"] == step]
                    cells = [x for w in ("human", "27B", "9B") for x in cell([r for r in rs if size(r["writer"]) == w])]
                    if rs:
                        out.append(f"| {m} | {chain} | {step} | " + " | ".join(cells) + " |")
        out.append("")
    if ho and known and known.is_file():
        latent = {}
        for r in csv.DictReader(known.open()):
            first = STEPS[r["chain"]][0]
            faults = {f"{first}/{k}" for k in r["probe_failed_checks"].split()} - TYPE_ONLY - {PLANTED, f"{first}/accounts/no_phantom"}
            if faults:
                latent[r["task"]] = faults
        out += ["## Faults inherited with first-step code that had passed its hidden suite", "",
                "A fault counts as still present if one of the checks that failed on the inherited code fails on the code after the step.", "",
                "| maintainer | chain | after step | inherited code bases with a fault | runs | fault still present | still present among runs that pass every hidden suite |",
                "|---|---|---|---|---|---|---|"]
        for m in ("27B", "9B"):
            for chain, steps in STEPS.items():
                for step in steps[1:]:
                    rs = [r for r in ho if size(r["model"]) == m and r["chain"] == chain and r["step"] == step and r["task"] in latent and not r["probe_error"]]
                    if not rs:
                        continue
                    alive = [bool(latent[r["task"]] & set(r["failed_checks"].split())) for r in rs]
                    ok = [a for r, a in zip(rs, alive, strict=True) if passed(r)]
                    out.append(f"| {m} | {chain} | {step} | {len({r['task'] for r in rs})} | {len(rs)} | {sum(alive)}/{len(rs)} | {sum(ok)}/{len(ok)} |")
        out.append("")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--known", type=Path, help="measures.csv of quality_measures.py over the hand-off sets (first-step probe results)")
    args = ap.parse_args()
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for part in pool.map(rows_for, args.jobs) for r in part]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rows = [{k: str(v) for k, v in r.items()} for r in rows]
    (args.out.parent / "report.md").write_text(report(rows, args.known))
    print(f"{len(rows)} step workspaces from {len(args.jobs)} jobs -> {args.out}; probe errors: {sum(bool(r['probe_error']) for r in rows)}")


if __name__ == "__main__":
    main()
