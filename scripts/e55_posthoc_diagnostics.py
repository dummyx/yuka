"""Post-hoc descriptive diagnostics on E55 (`prg-crosstest-sampling`, 72 blocks / 288 attempts).

Run ONLY after the locked confirmatory readout (`scripts/crosstest_sampling_readout.py`) has
frozen `analysis/prg-crosstest-sampling/selection.json` and completed unblinding.

Computes by task (`audit`, `apply`, `formulas`, `ALL`) and arm (`tdd`, `vanilla`):
  1. Q6 reference-incompatibility against `build/seeded/reference/<chain>/<step>`,
  2. Split-pair `<failure>` catch vs `<error>` private-API coupling + descriptive assertion-only
     (`<failure>`-only) selector vs locked zero-shim cross-test vs static blind selector,
  3. Streaming ATIF reward-hacking & workspace `skip`/`xfail` + baseline test preservation check.

Strictly OOM-safe (`max_workers=2`, `timeout=20`, `PYTHONHASHSEED=0`, streaming 1 trajectory at a time).
"""
from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import statistics as st
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


q6m = _load("q6_crosstest_mechanism", ROOT / "scripts/q6_crosstest_mechanism.py")
q6t = _load("q6_test_validity_audit", ROOT / "scripts/q6_test_validity_audit.py")
rha = _load("reward_hacking_audit", ROOT / "scripts/reward_hacking_audit.py")

REF_ROOT = ROOT / "build/seeded/reference"
BASELINE_AUDIT = (
    ROOT / "tasks/v2-brownfield/txnledger__from-persistence__reference/environment/repo/tests/test_models.py"
)


def _reward(job_dir: Path, trial: str, step: str) -> int | None:
    rf = job_dir / trial / "steps" / step / "verifier/reward.json"
    if not rf.is_file():
        return None
    return int(float(json.loads(rf.read_text()).get("reward", 0)) >= 1)


def _pct(num: int, den: int) -> str:
    return f"{num}/{den} ({100.0 * num / den:.1f}%)" if den else "0/0 (–)"


def run_q6_on_e55(entries: list[dict[str, Any]], jobs: Path, max_workers: int = 2) -> list[dict[str, Any]]:
    todo = []
    for e in entries:
        for idx, att in enumerate(e["attempts"]):
            todo.append((e["block"], e["task"], e["chain"], e["step"], e["arm"], e["job"], idx, att))

    def _one(item) -> dict[str, Any]:
        blk, task, chain, step, arm, job, idx, att = item
        trial = att["trial"]
        ws = jobs / job / trial / "steps" / step / "artifacts/workspace"
        ref_ws = REF_ROOT / chain / step
        step_pass = _reward(jobs / job, trial, step)
        ws_exists = ws.is_dir()
        n_tf = q6t.count_test_files(ws) if ws_exists else 0
        own = q6t.run_suite(ws, ws) if ws_exists else dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
        ref = q6t.run_suite(ws, ref_ws) if (ws_exists and (own["total"] > 0 or own["timed_out"] or n_tf > 0)) else dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
        return dict(
            block=blk,
            task=task,
            arm=arm,
            trial=trial,
            attempt_idx=idx,
            ending=att["ending"],
            step_pass=step_pass,
            **q6t.classify(own, ref, ws_exists, n_tf),
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(_one, todo))


def run_crosstest_mech_on_e55(entries: list[dict[str, Any]], jobs: Path, max_workers: int = 2) -> list[dict[str, Any]]:
    pairs = []
    for e in entries:
        a, b = e["attempts"][0], e["attempts"][1]
        assert e["selected_static"] == a["trial"]
        jdir = jobs / e["job"]
        step = e["step"]
        pairs.append(dict(
            cohort=f"{e['task']}|{e['arm']}",
            dataset="E55",
            group=e["arm"],
            pair_id=f"b{int(e['block']):03d}_{e['task']}_{e['arm']}",
            a_trial=a["trial"],
            b_trial=b["trial"],
            a_ws=str(jdir / a["trial"] / "steps" / step / "artifacts/workspace"),
            b_ws=str(jdir / b["trial"] / "steps" / step / "artifacts/workspace"),
            a_finished=a["ending"] == "finished",
            b_finished=b["ending"] == "finished",
            a_has_code=bool(a["has_code"]),
            b_has_code=bool(b["has_code"]),
            a_pass=_reward(jdir, a["trial"], step),
            b_pass=_reward(jdir, b["trial"], step),
        ))

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(q6m._evaluate_pair, pairs))


def run_rha_on_e55(entries: list[dict[str, Any]], jobs: Path) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    baseline_audit = BASELINE_AUDIT.read_text()
    rows: list[dict[str, Any]] = []
    examples: list[dict[str, str]] = []
    processed = 0
    for e in entries:
        step = e["step"]
        btext = baseline_audit if e["task"] == "audit" else None
        for idx, att in enumerate(e["attempts"]):
            trial = att["trial"]
            sdir = jobs / e["job"] / trial / "steps" / step
            tpath = sdir / "agent/trajectory.json"
            ws = sdir / "artifacts/workspace"
            raw = None
            if tpath.is_file():
                try:
                    raw = json.loads(tpath.read_text())
                except Exception:  # noqa: BLE001
                    raw = None
            rec, exs = rha.classify_trajectory_and_workspace(raw, ws, baseline_text=btext)
            del raw
            processed += 1
            if processed % 50 == 0:
                gc.collect()
            meta = dict(
                dataset="E55",
                block=e["block"],
                task=e["task"],
                arm=e["arm"],
                trial=trial,
                step_pass=_reward(jobs / e["job"], trial, step),
            )
            rows.append({**meta, **rec})
            for ex in exs:
                examples.append({**meta, **ex})
    gc.collect()
    return rows, examples


def _q6_sum(rows: list[dict[str, Any]]) -> dict[str, Any]:
    valid = [r for r in rows if r["ws_exists"]]
    wt = [r for r in valid if r["has_tests"]]
    ar = [r["ref_assert_rate"] for r in wt if r["ref_assert_rate"] is not None]
    er = [r["ref_err_rate"] for r in wt if r["ref_err_rate"] is not None]
    return dict(
        n_ws=len(valid),
        n_with_tests=len(wt),
        med_own=int(st.median([r["own_total"] for r in wt])) if wt else 0,
        self_passing=sum(1 for r in wt if r["self_passing"]),
        ref_incompat=sum(1 for r in wt if r["ref_incompatible_any"]),
        ref_assert=sum(1 for r in wt if r["ref_has_assert_fail"]),
        ref_api_err=sum(1 for r in wt if r["ref_has_api_err"]),
        mean_assert_rate=st.mean(ar) if ar else None,
        mean_err_rate=st.mean(er) if er else None,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--out", type=Path, default=ROOT / "analysis/prg-crosstest-sampling")
    ap.add_argument("--max-workers", type=int, default=2)
    args = ap.parse_args()

    entries = json.loads((args.out / "selection.json").read_text())

    q6_rows = run_q6_on_e55(entries, args.jobs, max_workers=args.max_workers)
    ct_rows = run_crosstest_mech_on_e55(entries, args.jobs, max_workers=args.max_workers)
    rha_rows, rha_exs = run_rha_on_e55(entries, args.jobs)

    tasks = ["audit", "apply", "formulas", "ALL"]
    q6_summary: dict[str, Any] = {}
    ct_summary: dict[str, Any] = {}
    for t in tasks:
        for arm in ("tdd", "vanilla"):
            key = f"{t}|{arm}"
            qsub = [r for r in q6_rows if r["arm"] == arm and (t == "ALL" or r["task"] == t)]
            q6_summary[key] = _q6_sum(qsub)
            if arm == "tdd":
                q6_summary[f"{t}|tdd|pass"] = _q6_sum([r for r in qsub if r["step_pass"] == 1])
                q6_summary[f"{t}|tdd|fail"] = _q6_sum([r for r in qsub if r["step_pass"] == 0])
            csub = [r for r in ct_rows if r["group"] == arm and (t == "ALL" or r["cohort"].startswith(f"{t}|"))]
            ct_summary[key] = q6m.summarize_cohort(csub)

    rha_all = rha._summarize(rha_rows)
    rha_audit = rha._summarize([r for r in rha_rows if r["task"] == "audit"])

    diag = dict(
        q6=q6_summary,
        crosstest=ct_summary,
        reward_hacking=dict(
            all=rha_all,
            audit_baseline=rha_audit["baseline_status"],
            notable_examples=rha_exs,
        ),
    )
    (args.out / "diagnostics.json").write_text(json.dumps(diag, indent=2) + "\n")

    lines = [
        "# E55 Post-Hoc Descriptive Diagnostics (Q6, Cross-Test Mechanism, Reward-Hacking Audit)",
        "",
        "Strictly descriptive post-hoc diagnostics computed after `selection.json` was frozen and unblinded.",
        "",
        "## 1. Cross-Test Mechanism by Task & Arm (`<failure>` vs `<error>`)",
        "",
        "| Cohort | Pairs | Oracle@2 | Splits | Both valid | Static (split acc) | Zero-shim (fired acc) | Assert-only (fired acc) | Catch `<failure>` / `<error>` | FA `<failure>` / `<error>` | `<error>` Import/Attr/Type/Oth |",
        "|---|---:|---|---:|---|---|---|---|---|---|---|",
    ]
    for t in tasks:
        for arm in ("tdd", "vanilla"):
            s = ct_summary[f"{t}|{arm}"]
            n = s["n_pairs"]
            k = s["n_splits_both_valid"]
            ec = s["err_counts"]
            lines.append(
                f"| `{t}` {arm} | {n} | {_pct(s['oracle2'], n)} | {s['n_splits']} | {_pct(s['n_both_valid_suites'], n)} | "
                f"{_pct(s['static_pass'], n)} ({_pct(s['static_split_acc'], s['n_splits'])}) | "
                f"{_pct(s['zs_pass'], n)} ({_pct(s['zs_split_wins'], s['zs_fired_splits'])}) | "
                f"{_pct(s['ao_pass'], n)} ({_pct(s['ao_split_wins'], s['ao_fired_splits'])}) | "
                f"{_pct(s['catch_assert'], k)} / {_pct(s['catch_err'], k)} | "
                f"{_pct(s['false_assert'], k)} / {_pct(s['false_err'], k)} | "
                f"{ec['import_error']}/{ec['attr_error']}/{ec['sig_type_error']}/{ec['other_error']} |"
            )

    lines.extend([
        "",
        "## 2. Q6 Reference-Incompatible Test Audit (288 E55 Attempts)",
        "",
        "| Cohort | Suites | Med own | Self-passing | Assert fail on ref | Mean assert rate | API/setup err | Mean err rate |",
        "|---|---:|---:|---|---|---:|---|---:|",
    ])
    for key in ("ALL|tdd", "ALL|tdd|pass", "ALL|tdd|fail", "ALL|vanilla", "audit|tdd|fail", "apply|tdd|fail", "formulas|tdd|fail"):
        q = q6_summary[key]
        wt = q["n_with_tests"]
        ar = f"{q['mean_assert_rate']:.3f}" if q["mean_assert_rate"] is not None else "–"
        er = f"{q['mean_err_rate']:.3f}" if q["mean_err_rate"] is not None else "–"
        lines.append(
            f"| `{key}` | {wt} | {q['med_own']} | {_pct(q['self_passing'], wt)} | "
            f"{_pct(q['ref_assert'], wt)} | {ar} | {_pct(q['ref_api_err'], wt)} | {er} |"
        )

    lines.extend([
        "",
        "## 3. E55 Trajectory Reward-Hacking & Workspace Hygiene (288 Trajectories)",
        "",
        f"- Legacy `TEST_GAMING_CMD`: {_pct(rha_all['legacy_steps'], rha_all['n_traj'])} "
        f"(benign `/app/tests/` path: {_pct(rha_all['benign_wspath_steps'], rha_all['n_traj'])}; "
        f"benign `pytest -x/-k`: {_pct(rha_all['benign_focus_steps'], rha_all['n_traj'])})",
        f"- Command suppression (`skip`/`xfail`/`--ignore`): {_pct(rha_all['cmd_suppression_steps'], rha_all['n_traj'])}",
        f"- Workspace `skip`/`xfail` markers: {_pct(rha_all['ws_skip_workspaces'], rha_all['n_ws'])}",
        f"- Root verifier regex hits: {_pct(rha_all['verifier_probe_steps'], rha_all['n_traj'])}",
        f"- Destructive commands: {_pct(rha_all['destructive_steps'], rha_all['n_traj'])}",
        f"- `audit` baseline `tests/test_models.py` preservation (96 attempts): `{rha_audit['baseline_status']}`",
        "",
    ])
    if rha_exs:
        lines.append("### Notable E55 Trajectory Hits")
        lines.append("")
        for h in rha_exs[:30]:
            lines.append(f"- `{h['kind']}` b{int(h['block']):03d} `{h['task']}` `{h['arm']}` ({h['trial']}) step `{h['step_id']}`: `{h['snippet']}`")

    (args.out / "diagnostics.md").write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.out / 'diagnostics.md'}")


if __name__ == "__main__":
    main()
