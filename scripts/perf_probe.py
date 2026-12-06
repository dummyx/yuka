"""Offline Deterministic Asymptotic Scaling & Heap-Allocation Oracle (`scripts/perf_probe.py`).

Evaluates any Yuka workspace at scaled input sizes `N` and `5N` inside an isolated `python -I`
subprocess (no GPU, zero network, hardware-independent):

  - `ins_n`, `ins_5n`, `ins_scale = ins_5n / ins_n`: exact Python 3.12 PEP 669 VM instruction
    counts (`sys.monitoring.events.INSTRUCTION`; ICC = 1.000 across hosts and thread load).
    For a 5x input step, O(1) ~ 1x, O(N) ~ 5x, O(N log N) ~ 6-7x, O(N^2) ~ 25x.
  - `mem_n`, `mem_5n`, `mem_scale = mem_5n / mem_n`: exact peak traced heap bytes (`tracemalloc`).
  - `t_n_ms`, `t_5n_ms`, `t_scale`: median-of-3 wall-clock timing (GC disabled), used ONLY as a
    guard for C-builtin superlinear loops (`list.pop(0)`, `x in list`, `copy.deepcopy`) where
    `t_5n_ms >= 5.0` and `t_scale > 12.0`.
  - `superlinear`: True if `ins_scale > 12.0` or (`t_5n_ms >= 5.0` and `t_scale > 12.0`) or timeout.
  - `log10_ins_vs_ref`: `log10(ins_5n / ref_ins_5n)` against the step's reference workspace
    (outlier-safe relative work, following arXiv:2607.01211).
  - `spec_implied`: True where asymptotic scaling is required by the step specification
    (`ratelimit` `keyed`/`hardening`, `cronspec` `schedule`/`zones`, `gridcalc` `recalc`/`restructure`);
    False where scaling is an unprompted architectural choice (`Ding 2610.30635`).

Usage:
    uv run python scripts/perf_probe.py --audit-out analysis/q2-validity-audit
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yuka.tasks import reference_workspace

ROOT = Path(__file__).resolve().parent.parent

CHAIN_STEPS = {
    "ratelimit": ["bucket", "keyed", "hardening"],
    "txnledger": ["core", "currency", "persistence", "audit"],
    "jpatch": ["apply", "diff", "merge", "sequences"],
    "cronspec": ["parse", "schedule", "zones"],
    "gridcalc": ["formulas", "recalc", "restructure"],
}

SPEC_IMPLIED = {
    ("ratelimit", "keyed"),
    ("ratelimit", "hardening"),
    ("cronspec", "schedule"),
    ("cronspec", "zones"),
    ("gridcalc", "recalc"),
    ("gridcalc", "restructure"),
}

WORKER = r"""
import gc, json, sys, time, tracemalloc
ws, chain, step = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, ws)
sys.path.insert(0, ws + "/src")

TOOL = sys.monitoring.PROFILER_ID
count = 0
def _inc(code, offset):
    global count
    count += 1

def measure_once(fn):
    global count
    gc.collect()
    gc.disable()
    try:
        count = 0
        sys.monitoring.use_tool_id(TOOL, "yuka_perf")
        sys.monitoring.register_callback(TOOL, sys.monitoring.events.INSTRUCTION, _inc)
        sys.monitoring.set_events(TOOL, sys.monitoring.events.INSTRUCTION)
        fn()
        sys.monitoring.set_events(TOOL, 0)
        sys.monitoring.free_tool_id(TOOL)
        ins = count

        tracemalloc.start()
        fn()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        ts = []
        for _ in range(3):
            t0 = time.perf_counter()
            fn()
            ts.append(time.perf_counter() - t0)
        return ins, peak, sorted(ts)[1]
    finally:
        try:
            sys.monitoring.set_events(TOOL, 0)
            sys.monitoring.free_tool_id(TOOL)
        except Exception:
            pass
        if tracemalloc.is_tracing():
            tracemalloc.stop()
        gc.enable()

if chain == "txnledger":
    from ledger import Ledger
    def make_workload(n):
        def run():
            lg = Ledger()
            for i in range(n):
                lg.record(f"acct_{i % 10}", (i % 7) + 1, "credit")
            for i in range(n):
                lg.balance(f"acct_{i % 10}")
                lg.history(f"acct_{i % 10}", limit=5)
        return run
    s1, s2 = 200, 1000
elif chain == "ratelimit":
    if step == "bucket":
        from ratelimit import TokenBucket
        def make_workload(n):
            def run():
                now = [0.0]
                b = TokenBucket(100, 10.0, clock=lambda: now[0])
                call = getattr(b, "acquire", None) or getattr(b, "allow")
                for i in range(n):
                    now[0] = i * 0.01
                    call(1)
            return run
        s1, s2 = 400, 2000
    else:
        from ratelimit import SlidingWindowLimiter
        def make_workload(n):
            def run():
                now = [0.0]
                sw = SlidingWindowLimiter(n, 100.0, lambda: now[0])
                call = getattr(sw, "acquire", None) or getattr(sw, "allow")
                for i in range(n):
                    now[0] = i * 0.01
                    call(1)
            return run
        s1, s2 = 300, 1500
elif chain == "jpatch":
    import jpatch
    if step == "apply":
        def make_workload(n):
            doc = {"items": list(range(n))}
            patch = [{"op": "replace", "path": f"/items/{i}", "value": i + 1} for i in range(n)]
            def run():
                jpatch.apply_patch(doc, patch)
            return run
        s1, s2 = 60, 300
    else:
        def make_workload(n):
            a = list(range(n))
            b = [i if i % 5 else i + 1000 for i in range(n)]
            def run():
                p = jpatch.make_patch(a, b, arrays="lcs") if step == "sequences" else jpatch.make_patch(a, b)
                jpatch.apply_patch(a, p)
            return run
        s1, s2 = 40, 200
elif chain == "cronspec":
    from cronspec import CronExpr
    if step == "parse":
        from datetime import datetime
        def make_workload(n):
            dts = [datetime(2026, (i % 12) + 1, (i % 28) + 1, i % 24, i % 60) for i in range(n)]
            def run():
                e = CronExpr.parse("*/5 9-17 1,15 * mon-fri")
                for d in dts:
                    e.matches(d)
            return run
        s1, s2 = 300, 1500
    else:
        from datetime import datetime
        def make_workload(n):
            e = CronExpr.parse("15 4 29 2 *")
            dt = datetime(2025, 1, 1, 0, 0)
            def run():
                cur = dt
                for _ in range(n):
                    cur = e.next(cur)
            return run
        s1, s2 = 2, 10
elif chain == "gridcalc":
    from gridcalc import Sheet
    def make_workload(n):
        def run():
            sh = Sheet()
            sh.set("A1", 1)
            for i in range(2, n + 1):
                sh.set(f"A{i}", f"=A{i-1}+1")
            for k in range(30):
                sh.set("A1", k + 2)
                sh.get(f"A{n}")
        return run
    s1, s2 = 50, 250

i1, m1, t1 = measure_once(make_workload(s1))
i2, m2, t2 = measure_once(make_workload(s2))
print(json.dumps({
    "ins_n": i1,
    "ins_5n": i2,
    "ins_scale": i2 / max(1, i1),
    "mem_n": m1,
    "mem_5n": m2,
    "mem_scale": m2 / max(1, m1),
    "t_n_ms": t1 * 1000.0,
    "t_5n_ms": t2 * 1000.0,
    "t_scale": t2 / max(1e-9, t1),
    "error": "",
}))
"""


def probe_workspace(workspace: Path, chain: str, step: str, ref_ins_5n: int | None = None, timeout: float = 20.0) -> dict:
    spec_imp = (chain, step) in SPEC_IMPLIED
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-c", WORKER, str(workspace), chain, step],
            capture_output=True, text=True, timeout=timeout,
        )
        if p.returncode != 0:
            err = p.stderr.strip().splitlines()[-1] if p.stderr.strip() else f"rc={p.returncode}"
            return {
                "ins_n": None, "ins_5n": None, "ins_scale": None,
                "mem_n": None, "mem_5n": None, "mem_scale": None,
                "t_n_ms": None, "t_5n_ms": None, "t_scale": None,
                "superlinear": None, "log10_ins_vs_ref": None,
                "spec_implied": spec_imp, "perf_error": err,
            }
        d = json.loads(p.stdout.strip().splitlines()[-1])
        superlin = bool(d["ins_scale"] > 12.0 or (d["t_5n_ms"] >= 5.0 and d["t_scale"] > 12.0))
        log_vs_ref = math.log10(d["ins_5n"] / ref_ins_5n) if (ref_ins_5n and d["ins_5n"] > 0) else None
        return {
            "ins_n": d["ins_n"], "ins_5n": d["ins_5n"], "ins_scale": d["ins_scale"],
            "mem_n": d["mem_n"], "mem_5n": d["mem_5n"], "mem_scale": d["mem_scale"],
            "t_n_ms": d["t_n_ms"], "t_5n_ms": d["t_5n_ms"], "t_scale": d["t_scale"],
            "superlinear": superlin, "log10_ins_vs_ref": log_vs_ref,
            "spec_implied": spec_imp, "perf_error": "",
        }
    except subprocess.TimeoutExpired:
        return {
            "ins_n": None, "ins_5n": None, "ins_scale": None,
            "mem_n": None, "mem_5n": None, "mem_scale": None,
            "t_n_ms": None, "t_5n_ms": None, "t_scale": None,
            "superlinear": True, "log10_ins_vs_ref": None,
            "spec_implied": spec_imp, "perf_error": "TIMEOUT",
        }


def compute_reference_baselines() -> dict[tuple[str, str], dict]:
    refs: dict[tuple[str, str], dict] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        for chain, steps in CHAIN_STEPS.items():
            cdir = ROOT / "tasks/chains" / chain
            for step in steps:
                ws = reference_workspace(cdir, step, tdir / f"{chain}_{step}")
                r = probe_workspace(ws, chain, step)
                assert not r["perf_error"], f"Reference {chain}/{step} failed perf probe: {r['perf_error']}"
                r["log10_ins_vs_ref"] = 0.0
                refs[(chain, step)] = r
    return refs


def run_audit_tables(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    refs = compute_reference_baselines()
    (out_dir / "perf_reference.json").write_text(
        json.dumps({f"{c}/{s}": v for (c, s), v in refs.items()}, indent=2) + "\n"
    )

    # 1. Score all 424 completed chain profiles (excluding unread tsubame-matrix-quote)
    sources = [
        ("prg-quote", ROOT / "analysis/prg-matrix-quote-all/profile.csv", {}),
        ("prg-quote", ROOT / "analysis/prg-matrix-quote-cg/profile.csv", {}),
        ("tsubame-unquoted", ROOT / "analysis/quality-profile-existing/profile_chains.csv", {"jpatch": "merge", "txnledger": "persistence"}),
        ("tsubame-unquoted", ROOT / "analysis/quality-profile-existing/profile_gridcalc.csv", {}),
    ]
    tasks = []
    for cohort, path, ends in sources:
        for r in csv.DictReader(path.open()):
            assert "tsubame-matrix-quote" not in r["job"], "Must not touch unread E44"
            chain = r["chain"]
            step = ends.get(chain, CHAIN_STEPS[chain][-1])
            ws = ROOT / "jobs" / r["job"] / r["trial"] / "steps" / step / "artifacts" / "workspace"
            tasks.append((cohort, r["job"], r["trial"], r["scaffold"], r["model"], r["strategy"], chain, step, r["all_pass"], ws))

    def _one_chain(item):
        cohort, job, trial, scaf, model, strat, chain, step, all_pass, ws = item
        base = {
            "cohort": cohort, "job": job, "trial": trial, "scaffold": scaf,
            "model": model, "strategy": strat, "chain": chain, "step": step, "all_pass": all_pass,
        }
        if not ws.is_dir() or not any(ws.iterdir()):
            base.update({
                "ins_n": None, "ins_5n": None, "ins_scale": None,
                "mem_n": None, "mem_5n": None, "mem_scale": None,
                "t_n_ms": None, "t_5n_ms": None, "t_scale": None,
                "superlinear": None, "log10_ins_vs_ref": None,
                "spec_implied": (chain, step) in SPEC_IMPLIED, "perf_error": "NO_WORKSPACE",
            })
            return base
        base.update(probe_workspace(ws, chain, step, refs[(chain, step)]["ins_5n"]))
        return base

    with ThreadPoolExecutor(max_workers=6) as pool:
        chain_rows = list(pool.map(_one_chain, tasks))

    c_out = out_dir / "perf_chains.csv"
    with c_out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(chain_rows[0]))
        w.writeheader()
        w.writerows(chain_rows)

    valid = [r for r in chain_rows if not r["perf_error"]]
    print(f"perf_probe: {len(valid)}/{len(chain_rows)} chain final-step workspaces scored -> {c_out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("workspace", nargs="?", type=Path, help="Single workspace path (optional)")
    ap.add_argument("--chain", type=str)
    ap.add_argument("--step", type=str)
    ap.add_argument("--audit-out", type=Path, help="Score all completed chain runs into this directory")
    args = ap.parse_args()
    if args.audit_out:
        run_audit_tables(args.audit_out)
    elif args.workspace and args.chain and args.step:
        refs = compute_reference_baselines()
        print(json.dumps(probe_workspace(args.workspace, args.chain, args.step, refs[(args.chain, args.step)]["ins_5n"]), indent=2))
    else:
        ap.error("Provide either --audit-out <dir> or (<workspace> --chain <c> --step <s>)")


if __name__ == "__main__":
    main()
