"""E56 pre-registered confirmatory evaluation (`prg-organic-amortization`). Written & unit-tested BEFORE launch.

Requires all 18 paired blocks (36 Harbor jobs, 72 3-step `diff -> merge -> sequences` Terminus-2 vanilla
continuations) to be complete before reading any outcomes.

Pre-registered confirmatory family (Holm alpha = 0.05 across 3 two-sided paired within-block sign-flip
permutation tests, 20,000 draws, seed 20261212, directional signs required):
  A1. Earlier-suite regression protection: `any_regression` is lower on organic TDD-origin repos than
      paired organic vanilla-origin repos (`tdd_origin - vanilla_origin < 0`).
  A2. End-of-lifecycle stated behaviours missed at `sequences`: `missed_end` is lower on TDD-origin repos
      (`tdd_origin - vanilla_origin < 0`).
  A3. Surviving defect-mutant detection at `sequences` after 3 vanilla maintenance steps: `mutant_kill_end`
      is higher on TDD-origin repos (`tdd_origin - vanilla_origin > 0`).

Descriptive (reported with paired bootstrap 95% CIs, not in Holm family): `all_pass` (all 3 steps pass
strictly), `rewrite_diff` (`hyg_lines_deleted / inherited_sloc` at `diff`), step endings, output tokens.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import random
import statistics as st
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from prg.organic_amortization import DATASET_REL, SUCC_STEPS, schedule

from yuka.analysis import code, hygiene
from yuka.analysis.loader import StepRecord
from yuka.analysis.report import step_ending


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def paired_sign_flip_perm(diffs: list[float], n_perm: int = 20000, seed: int = 20261212) -> tuple[float, float]:
    """Two-sided exact/Monte Carlo paired sign-flip permutation test on within-block differences."""
    assert diffs
    obs = st.mean(diffs)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_perm):
        s = sum(d if rng.getrandbits(1) else -d for d in diffs) / len(diffs)
        if abs(s) >= abs(obs) - 1e-12:
            hits += 1
    return obs, (hits + 1) / (n_perm + 1)


def paired_bootstrap_ci(diffs: list[float], n_boot: int = 10000, seed: int = 20261212) -> tuple[float, float]:
    assert diffs
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(st.mean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
    return means[int(0.025 * n_boot)], means[int(0.975 * n_boot)]


def holm_adjust(raw_p: list[float]) -> list[float]:
    m = len(raw_p)
    order = sorted(range(m), key=lambda i: raw_p[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, raw_p[i] * (m - rank)))
        adj[i] = running
    return adj


def _step_rewards(trial: Path, step: str) -> dict[str, float]:
    rf = trial / "steps" / step / "verifier/reward.json"
    if not rf.is_file():
        return {}
    return {k: float(v) for k, v in json.loads(rf.read_text()).items() if isinstance(v, (int, float))}


def evaluate_family(block_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute pre-registered A1-A3 Holm verdicts and descriptive CIs from paired block-level rows."""
    a1_d = [r["tdd_any_regression"] - r["van_any_regression"] for r in block_rows if r["tdd_any_regression"] is not None and r["van_any_regression"] is not None]
    a2_d = [r["tdd_missed_end"] - r["van_missed_end"] for r in block_rows if r["tdd_missed_end"] is not None and r["van_missed_end"] is not None]
    a3_d = [r["tdd_mutant_kill_end"] - r["van_mutant_kill_end"] for r in block_rows if r["tdd_mutant_kill_end"] is not None and r["van_mutant_kill_end"] is not None]

    n_exp = len(block_rows)
    any_missing = (len(a1_d) != n_exp) or (len(a2_d) != n_exp) or (len(a3_d) != n_exp)

    obs1, p1 = paired_sign_flip_perm(a1_d)
    obs2, p2 = paired_sign_flip_perm(a2_d)
    obs3, p3 = paired_sign_flip_perm(a3_d)
    hp = holm_adjust([p1, p2, p3])

    ap_d = [r["tdd_all_pass"] - r["van_all_pass"] for r in block_rows if r["tdd_all_pass"] is not None and r["van_all_pass"] is not None]
    rw_d = [r["tdd_rewrite_diff"] - r["van_rewrite_diff"] for r in block_rows if r["tdd_rewrite_diff"] is not None and r["van_rewrite_diff"] is not None]

    return dict(
        n_blocks=n_exp,
        any_missing=any_missing,
        A1=dict(diff=obs1, raw_p=p1, holm_p=hp[0], holds=(not any_missing) and (obs1 < 0) and (hp[0] <= 0.05), n=len(a1_d)),
        A2=dict(diff=obs2, raw_p=p2, holm_p=hp[1], holds=(not any_missing) and (obs2 < 0) and (hp[1] <= 0.05), n=len(a2_d)),
        A3=dict(diff=obs3, raw_p=p3, holm_p=hp[2], holds=(not any_missing) and (obs3 > 0) and (hp[2] <= 0.05), n=len(a3_d)),
        all_pass=dict(diff=st.mean(ap_d), ci95=paired_bootstrap_ci(ap_d), n=len(ap_d)) if ap_d else None,
        rewrite_diff=dict(diff=st.mean(rw_d), ci95=paired_bootstrap_ci(rw_d), n=len(rw_d)) if rw_d else None,
    )


def readout(jobs: Path, dataset_dir: Path, out: Path, max_workers: int = 2) -> None:
    roster = list(schedule(dataset_dir / "index.json"))
    records: dict[str, list[Path]] = {}
    for _blk, _arm, _task, job_name in roster:
        jdir = jobs / job_name
        trials = sorted(p.parent for p in jdir.glob("*/result.json"))
        if len(trials) != 2 or not (jdir / "result.json").is_file():
            raise ValueError(f"{job_name} incomplete. E56 requires all {len(roster)} jobs before unblinding.")
        records[job_name] = trials

    matrix_profile = _load("matrix_profile", ROOT / "scripts/matrix_profile.py")
    probe_steps = matrix_profile.probe_steps
    n_beh = matrix_profile.n_behaviours("jpatch", "sequences")
    mutants = matrix_profile.defect_mutants("jpatch", "sequences")

    todo = [(blk, arm, task, jname, t) for blk, arm, task, jname in roster for t in records[jname]]

    def _score_trial(item) -> dict[str, Any]:
        blk, arm, task, jname, trial = item
        data = json.loads((trial / "result.json").read_text())
        sres_by_name = {s["step_name"]: s for s in data.get("step_results") or []}

        step_pass: list[int] = []
        reg_broken = False
        reg_available = True
        endings: list[str] = []
        tokens = 0
        tok_ok = True
        for step in SUCC_STEPS:
            rew = _step_rewards(trial, step)
            if "reward" in rew:
                step_pass.append(int(rew["reward"] >= 1.0))
            else:
                step_pass.append(0)
                reg_available = False
            if "regression_pass_frac" in rew:
                if rew["regression_pass_frac"] < 1.0 - 1e-9:
                    reg_broken = True
            else:
                reg_available = False

            sres = sres_by_name.get(step, {})
            exit_status = StepRecord(name=step, index=0, agent_dir=trial / "steps" / step / "agent").agent_exit()
            endings.append(
                step_ending({"agent_exit": exit_status, "exception": (sres.get("exception_info") or {}).get("exception_type")})
                if sres else "no step"
            )
            tval = (sres.get("agent_result") or {}).get("n_output_tokens")
            if tval is None:
                tok_ok = False
            else:
                tokens += int(tval)

        # Rewrite share at first handoff step `diff`
        snap = dataset_dir / task / "steps/diff/workdir/.yuka_handoff/workspace"
        ws_diff = trial / "steps/diff/artifacts/workspace"
        rewrite_diff = None
        if snap.is_dir() and ws_diff.is_dir():
            base_m = code.compute(snap, run_tools=False)
            hyg = hygiene.compute(ws_diff, snap)
            if base_m.sloc > 0 and hyg.lines_deleted is not None:
                rewrite_diff = hyg.lines_deleted / base_m.sloc

        # End-of-lifecycle probe missed & mutant kill at `sequences`
        ws_end = trial / "steps/sequences/artifacts/workspace"
        ws_lost = not (ws_end.is_dir() and any(ws_end.iterdir()))
        missed_end = None
        mutant_kill_end = None
        if not ws_lost:
            checks, err = probe_steps.probe("jpatch", "sequences", ws_end)
            if err:
                missed_end = 1.0
            else:
                failed = {k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY
                missed_end = len({"/".join(k.split("/")[:2]) for k in failed}) / n_beh
            mutant_kill_end = matrix_profile.tests_share(ws_end, "jpatch", mutants, "sequences")

        return dict(
            block=blk,
            origin_arm=arm,
            task=task,
            job=jname,
            trial=trial.name,
            any_regression=(float(reg_broken) if reg_available else None),
            all_pass=float(all(step_pass) and len(step_pass) == len(SUCC_STEPS)),
            steps_passed=sum(step_pass),
            missed_end=missed_end,
            mutant_kill_end=mutant_kill_end,
            rewrite_diff=rewrite_diff,
            workspace_lost=ws_lost,
            tokens=(tokens if tok_ok else None),
            endings=",".join(endings),
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        trial_rows = list(pool.map(_score_trial, todo))

    out.mkdir(parents=True, exist_ok=True)
    with (out / "trials.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(trial_rows[0].keys()))
        w.writeheader()
        w.writerows(trial_rows)

    def _mean(vals: list[float | None]) -> float | None:
        clean = [v for v in vals if v is not None]
        return st.mean(clean) if clean else None

    blocks = sorted({r["block"] for r in trial_rows})
    block_rows: list[dict[str, Any]] = []
    for blk in blocks:
        t = [r for r in trial_rows if r["block"] == blk and r["origin_arm"] == "tdd"]
        v = [r for r in trial_rows if r["block"] == blk and r["origin_arm"] == "vanilla"]
        block_rows.append(dict(
            block=blk,
            tdd_any_regression=_mean([r["any_regression"] for r in t]),
            van_any_regression=_mean([r["any_regression"] for r in v]),
            tdd_all_pass=_mean([r["all_pass"] for r in t]),
            van_all_pass=_mean([r["all_pass"] for r in v]),
            tdd_missed_end=_mean([r["missed_end"] for r in t]),
            van_missed_end=_mean([r["missed_end"] for r in v]),
            tdd_mutant_kill_end=_mean([r["mutant_kill_end"] for r in t]),
            van_mutant_kill_end=_mean([r["mutant_kill_end"] for r in v]),
            tdd_rewrite_diff=_mean([r["rewrite_diff"] for r in t]),
            van_rewrite_diff=_mean([r["rewrite_diff"] for r in v]),
        ))

    with (out / "blocks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(block_rows[0].keys()))
        w.writeheader()
        w.writerows(block_rows)

    res = evaluate_family(block_rows)
    (out / "summary.json").write_text(json.dumps(res, indent=2) + "\n")

    t_all = [r for r in trial_rows if r["origin_arm"] == "tdd"]
    v_all = [r for r in trial_rows if r["origin_arm"] == "vanilla"]
    end_counts = {
        arm: dict(Counter(e for r in sub for e in r["endings"].split(",")))
        for arm, sub in (("tdd", t_all), ("vanilla", v_all))
    }

    lines = [
        "# E56 Organic Two-Generation Maintenance Amortization RCT (`prg-organic-amortization`)",
        "",
        f"Paired E55 `jpatch/apply` blocks: **{res['n_blocks']}** ({len(trial_rows)} 3-step `diff -> merge -> sequences` Terminus-2 vanilla continuations).",
        f"Missing block outcomes: `{res['any_missing']}`.",
        "",
        "## Pre-registered confirmatory statements (Holm alpha = 0.05, 20,000 paired sign-flip draws, seed 20261212)",
        "",
        "| Statement | TDD-origin mean | Vanilla-origin mean | Diff (TDD − Vanilla) | Raw p | Holm p | Holds (0.05) |",
        "|---|---:|---:|---:|---:|---:|---|",
        f"| A1. Lower earlier-suite regression (`any_regression`) | {st.mean(r['tdd_any_regression'] for r in block_rows if r['tdd_any_regression'] is not None):.4f} | {st.mean(r['van_any_regression'] for r in block_rows if r['van_any_regression'] is not None):.4f} | {res['A1']['diff']:+.4f} | {res['A1']['raw_p']:.6g} | {res['A1']['holm_p']:.6g} | {res['A1']['holds']} |",
        f"| A2. Lower behaviours missed at `sequences` (`missed_end`) | {st.mean(r['tdd_missed_end'] for r in block_rows if r['tdd_missed_end'] is not None):.4f} | {st.mean(r['van_missed_end'] for r in block_rows if r['van_missed_end'] is not None):.4f} | {res['A2']['diff']:+.4f} | {res['A2']['raw_p']:.6g} | {res['A2']['holm_p']:.6g} | {res['A2']['holds']} |",
        f"| A3. Higher surviving mutant kill at `sequences` (`mutant_kill_end`) | {st.mean(r['tdd_mutant_kill_end'] for r in block_rows if r['tdd_mutant_kill_end'] is not None):.4f} | {st.mean(r['van_mutant_kill_end'] for r in block_rows if r['van_mutant_kill_end'] is not None):.4f} | {res['A3']['diff']:+.4f} | {res['A3']['raw_p']:.6g} | {res['A3']['holm_p']:.6g} | {res['A3']['holds']} |",
        "",
        "## Descriptive lifecycle metrics",
        "",
        f"- `all_pass` (all 3 steps pass strictly): TDD-origin `{st.mean(r['tdd_all_pass'] for r in block_rows):.3f}` vs Vanilla-origin `{st.mean(r['van_all_pass'] for r in block_rows):.3f}` (diff `{res['all_pass']['diff']:+.3f}`, 95% CI `[{res['all_pass']['ci95'][0]:+.3f}, {res['all_pass']['ci95'][1]:+.3f}]`)",
        f"- `rewrite_diff` (first hand-off step `diff`): TDD-origin `{st.mean(r['tdd_rewrite_diff'] for r in block_rows if r['tdd_rewrite_diff'] is not None):.3f}` vs Vanilla-origin `{st.mean(r['van_rewrite_diff'] for r in block_rows if r['van_rewrite_diff'] is not None):.3f}`",
        f"- Step endings (216 total): tdd-origin=`{end_counts['tdd']}`, vanilla-origin=`{end_counts['vanilla']}`.",
    ]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    print(f"Wrote {out / 'report.md'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--dataset", type=Path, default=ROOT / DATASET_REL)
    ap.add_argument("--out", type=Path, default=ROOT / "analysis/prg-organic-amortization")
    ap.add_argument("--max-workers", type=int, default=2)
    args = ap.parse_args()
    readout(args.jobs, args.dataset, args.out, max_workers=args.max_workers)
