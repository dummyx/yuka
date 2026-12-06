"""Orchestrate the analysis over one or more Harbor jobs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..util import read_json, write_json
from . import code as code_metrics
from . import hygiene as hygiene_metrics
from . import reference as reference_metrics
from . import trajectory as traj_metrics
from .loader import StepRecord, TrialRecord, load_jobs
from .maintainability import build as build_maintainability
from .maintainability import predictors
from .report import (
    cell_summary,
    design_summary,
    failed_tests_summary,
    maintainability_report,
    near_miss_summary,
    step_ending,
    step_endings_summary,
    step_quality_summary,
)

PREDICTOR_METRICS = ["code_cc_mean", "code_cc_max", "code_mi_mean", "code_duplication_ratio", "code_docstring_coverage",
                     "code_annotation_coverage", "code_function_length_mean", "code_nesting_max", "code_sloc",
                     "code_test_to_code_ratio", "code_ruff_violations", "code_security_total",
                     # design-level signals (structure.py) and distance from the reference solution (reference.py)
                     "code_cognitive_mean", "code_cognitive_max", "code_lcom4_mean", "code_fan_out_mean", "code_import_cycles",
                     "code_defensive_density", "code_swallowed_exceptions", "code_identifier_length_mean",
                     "code_dictionary_word_ratio", "code_magic_number_density", "code_test_assert_density",
                     "code_n_third_party_imports", "code_file_sloc_max",
                     "ref_similarity", "ref_sloc_ratio", "ref_api_recall", "ref_api_precision", "ref_api_signature_mismatch",
                     "hyg_diff_size", "hyg_scratch_files_left", "traj_n_agent_steps", "traj_rework_ratio"]
# code_* metrics whose change against the step's baseline is also recorded (delta_*)
DELTA_METRICS = ("cc_mean", "cc_max", "mi_mean", "sloc", "duplication_ratio", "n_functions", "security_total", "n_dependencies",
                 "public_symbols", "cognitive_total", "defensive_statements", "magic_numbers", "n_third_party_imports", "fan_out_max")


def _baseline_for(trial: TrialRecord, step: StepRecord, chain_roots: list[Path]) -> Path | None:
    if step.index > 0:
        prev = trial.steps[step.index - 1]
        return prev.workspace
    if trial.kind == "derived" and trial.task_path:
        first = trial.steps[0].name
        snap = trial.task_path / "steps" / first / "workdir" / ".yuka_handoff" / "workspace"
        if snap.is_dir():
            return snap
    if trial.task_path and (trial.task_path / "environment" / "repo").is_dir():
        return trial.task_path / "environment" / "repo"
    for root in chain_roots:
        cand = Path(root) / trial.chain / "environment" / "repo"
        if cand.is_dir():
            return cand
    return None


def _flatten(prefix: str, d: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for k, v in d.items():
        if isinstance(v, (dict, list, set)):
            continue
        out[f"{prefix}{k}"] = v
    return out


def analyse_step(trial: TrialRecord, step: StepRecord, chain_roots: list[Path], *, run_tools: bool, cache_dir: Path | None) -> dict[str, Any]:
    row: dict[str, Any] = {
        "job_name": trial.job_name, "trial_name": trial.trial_name, "task_name": trial.task_name, "kind": trial.kind,
        "chain": trial.chain, "experiment": trial.experiment, "agent": trial.agent, "model": trial.model,
        "agent_label": trial.agent_label, "model_label": trial.model_label, "strategy": trial.strategy,
        "attempt": trial.attempt, "is_human": trial.is_human, "successor_label": trial.successor_label,
        "predecessor_label": trial.predecessor_label, "predecessor_trial": (trial.handoff or {}).get("predecessor", {}).get("trial_name"),
        "boundary": (trial.handoff or {}).get("boundary"), "step": step.name, "step_index": step.index,
        "reward": step.reward, "step_pass": step.rewards.get("step_pass"), "step_pass_frac": step.rewards.get("step_pass_frac"),
        "regression_pass_frac": step.rewards.get("regression_pass_frac"), "tests_total": step.tests_total,
        "tests_passed": step.tests_passed, "outcome_source": step.outcome_source, "exception": step.exception or trial.exception,
        "agent_seconds": step.agent_seconds, "verifier_seconds": step.verifier_seconds,
        "input_tokens": step.input_tokens, "cache_tokens": step.cache_tokens, "output_tokens": step.output_tokens, "cost_usd": step.cost_usd,
        "workspace": str(step.workspace) if step.workspace else None, "workspace_source": step.workspace_source,
    }
    row["agent_exit"] = step.agent_exit()
    row["length_retries"] = step.length_retries()
    row["ending"] = step_ending(row)
    failed = step.failed_tests()
    row["failed_tests"] = failed
    row["n_failed_tests"] = len(failed)
    tm = traj_metrics.compute(step.trajectory())
    row.update(_flatten("traj_", tm.as_dict()))
    row["traj_stuck_flags"] = ",".join(tm.stuck_flags)
    row["traj_category_counts"] = json.dumps(tm.category_counts, sort_keys=True)
    if row["traj_total_tokens"] is None and step.input_tokens is not None:
        row["traj_total_tokens"] = (step.input_tokens or 0) + (step.output_tokens or 0)
    row["overclaim"] = bool(tm.final_message_claims_success and (step.reward is not None and step.reward < 1.0))

    baseline = _baseline_for(trial, step, chain_roots)
    row["baseline"] = str(baseline) if baseline else None
    cm = code_metrics.compute(step.workspace, run_tools=run_tools) if step.workspace else code_metrics.CodeMetrics()
    row.update(_flatten("code_", cm.as_dict()))
    row["code_smells_total"] = sum(cm.smells.values())
    if baseline and baseline.is_dir():
        bm = code_metrics.compute(baseline, run_tools=False)
        cur, base = cm.as_dict(), bm.as_dict()
        for k in DELTA_METRICS:
            a, b = cur.get(k), base.get(k)
            row[f"delta_{k}"] = (a - b) if a is not None and b is not None else None
    chain_dir = reference_metrics.find_chain_dir(trial.task_path, trial.chain, chain_roots, step.name)
    rm = reference_metrics.compute(step.workspace, chain_dir, step.name)
    row.update(_flatten("ref_", rm.as_dict()))
    row["ref_api_missing"] = ";".join(rm.api_missing)
    row["ref_api_extra_count"] = len(rm.api_extra)
    hm = hygiene_metrics.compute(step.workspace, baseline)
    row.update(_flatten("hyg_", hm.as_dict(include_changes=False)))
    row["_hygiene"] = hm
    if cache_dir and step.workspace:
        write_json(cache_dir / trial.job_name / f"{trial.trial_name}__{step.name}.json",
                   {"trajectory": tm.as_dict(), "code": cm.as_dict(include_files=True), "hygiene": hm.as_dict(), "reference": rm.as_dict()})
    return row


def run(paths: list[Path], out_dir: Path, *, manifest_paths: list[Path] | None = None, task_roots: list[Path] | None = None,
        run_tools: bool = True, keep_details: bool = True) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {"cells": []}
    for mp in manifest_paths or []:
        data = read_json(mp, {})
        manifest["cells"].extend(data.get("cells", []))
    task_roots = [Path(p) for p in (task_roots or [])]
    trials = load_jobs([Path(p) for p in paths], manifest=manifest, task_roots=task_roots)
    cache_dir = out_dir / "details" if keep_details else None

    step_rows: list[dict[str, Any]] = []
    trial_rows: list[dict[str, Any]] = []
    for trial in trials:
        rows = [analyse_step(trial, s, task_roots, run_tools=run_tools, cache_dir=cache_dir) for s in trial.steps]
        for i in range(len(rows) - 1):
            rows[i + 1]["self_churn_from_prev"] = hygiene_metrics.self_churn(rows[i]["_hygiene"], rows[i + 1]["_hygiene"])
        for r in rows:
            r.pop("_hygiene", None)
        step_rows.extend(rows)
        toks = [r.get("traj_total_tokens") for r in rows if r.get("traj_total_tokens") is not None]
        trial_rows.append({
            "job_name": trial.job_name, "trial_name": trial.trial_name, "task_name": trial.task_name, "kind": trial.kind,
            "chain": trial.chain, "experiment": trial.experiment, "agent_label": trial.agent_label, "model_label": trial.model_label,
            "strategy": trial.strategy, "attempt": trial.attempt, "reward": trial.reward, "rewards": trial.rewards,
            "exception": trial.exception, "n_steps": len(trial.steps), "steps_passed": sum(1 for s in trial.steps if (s.reward or 0) >= 1.0),
            # step-level exceptions (e.g. agent timeouts) leave the trial-level field empty; count them so the
            # cell table's "errors" does not hide truncated steps whose state was still verified
            "n_step_exceptions": sum(1 for s in trial.steps if s.exception),
            "total_tokens": sum(toks) if toks else None, "agent_seconds": sum(s.agent_seconds or 0 for s in trial.steps) or None,
            "predecessor_label": trial.predecessor_label, "successor_label": trial.successor_label,
        })

    _write_jsonl(out_dir / "steps.jsonl", step_rows)
    _write_jsonl(out_dir / "trials.jsonl", trial_rows)
    _write_csv(out_dir / "steps.csv", step_rows)
    _write_csv(out_dir / "trials.csv", trial_rows)
    maint = build_maintainability(step_rows)
    write_json(out_dir / "maintainability.json", maint)
    pred = predictors(step_rows, step_rows, PREDICTOR_METRICS)
    write_json(out_dir / "predictors.json", pred)

    md = ["# Yuka analysis", "", f"Jobs analysed: {len({r['job_name'] for r in trial_rows})}; trials: {len(trial_rows)}; steps: {len(step_rows)}", "",
          "## Outcome by cell", "", cell_summary(trial_rows, step_rows), "",
          "## Near misses: step-level pass fractions by cell", "",
          "_`reward` is strict (all new tests pass and no regression). These columns show how close failing steps were._", "",
          near_miss_summary(step_rows), "",
          "## How steps ended", "",
          "_finished = the agent stopped on its own; budget = its token or call limit ended the step (LimitsExceeded, StepTokenBudgetExceeded, MaxTurnsReached); "
          "gave up = another exit status from the agent (format-error strikes, length retries, context overflow); clock = Harbor's agent timeout; error = an exception without an exit status. "
          "A clock ending depends on how fast the server was that hour: a pass meant to measure code should show none._", "",
          step_endings_summary(step_rows), "",
          "## Most frequently failed hidden tests (agent trials only)", "",
          "_A test failed by every cell on a step usually means the instruction is ambiguous or the test over-specifies; check it before blaming the agents._", "",
          failed_tests_summary(step_rows), "",
          "## Code quality, hygiene and trajectory by cell (means over steps)", "", step_quality_summary(step_rows), "",
          "## Design signals and distance from the reference solution by cell (means over steps)", "",
          "_cognitive = SonarSource cognitive complexity per function; lcom4 = class cohesion (1 is cohesive); defensive = raise/except/assert/isinstance per 100 SLOC; "
          "ref similarity = size-weighted line similarity to the step's reference solution; api recall = share of the reference's public symbols present._", "",
          design_summary(step_rows), "",
          "## Cross-agent maintainability", "", maintainability_report(maint), ""]
    if pred["n"]:
        md += [f"## Which predecessor code metrics predict successor success? (Spearman, n={pred['n']} predecessors)", ""]
        md.append("| metric | rho |\n|---|---|\n" + "\n".join(f"| {k} | {v:.3f} |" if v is not None else f"| {k} | – |" for k, v in pred["spearman"].items()))
    flagged = [r for r in step_rows if r.get("traj_test_gaming_signals") or r.get("hyg_baseline_tests_modified") or r.get("traj_destructive_commands") or r.get("overclaim")]
    if flagged:
        md += ["", "## Flags (test gaming, test edits, destructive commands, overclaiming)", "",
               "| trial | step | gaming signals | baseline tests modified | destructive | overclaim | reward |", "|---|---|---|---|---|---|---|"]
        for r in flagged:
            md.append(f"| {r['trial_name']} | {r['step']} | {r.get('traj_test_gaming_signals')} | {r.get('hyg_baseline_tests_modified')} | {r.get('traj_destructive_commands')} | {r.get('overclaim')} | {r.get('reward')} |")
    (out_dir / "report.md").write_text("\n".join(md) + "\n")
    return {"trials": len(trial_rows), "steps": len(step_rows), "out_dir": str(out_dir), "maintainability": maint}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with open(path, "w") as f:
        f.writelines(json.dumps(r, default=str) + "\n" for r in rows)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("")
        return
    keys: list[str] = []
    seen: set[str] = set()
    for r in rows:
        for k in r:
            if k not in seen:
                seen.add(k)
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()})
