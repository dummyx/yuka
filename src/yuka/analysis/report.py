"""Markdown report rendering for analysis outputs."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from .stats import mean, std


def _fmt(v: Any, nd: int = 3) -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    if isinstance(v, tuple) and len(v) == 2:
        return f"[{v[0]:.2f}, {v[1]:.2f}]"
    return str(v)


def table(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(_fmt(c) for c in r) + " |")
    return "\n".join(out)


def cell_summary(trial_rows: list[dict[str, Any]], step_rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in trial_rows:
        groups[(r["experiment"] or "-", r["agent_label"], r["model_label"], r["strategy"] or "-", r["kind"])].append(r)
    rows = []
    for key, rs in sorted(groups.items()):
        rewards = [r["reward"] if r["reward"] is not None else 0.0 for r in rs]
        errors = sum(1 for r in rs if r["exception"] or r.get("n_step_exceptions"))
        toks = [r.get("total_tokens") for r in rs]
        secs = [r.get("agent_seconds") for r in rs]
        # reward sd across the cell's trials (attempts × tasks): None for n < 2; with n_attempts > 1 it separates
        # model ability from run-to-run noise, which one trial per cell cannot.
        rows.append([*key, len(rs), mean(rewards), std(rewards), sum(1 for x in rewards if x >= 1.0) / len(rs), errors, mean(toks), mean(secs)])
    return table(["experiment", "agent", "model", "strategy", "kind", "n", "mean reward", "reward sd", "pass rate", "trials w/ exceptions", "mean tokens", "mean agent s"], rows)


def step_quality_summary(step_rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in step_rows:
        groups[(r["agent_label"], r["model_label"], r["strategy"] or "-")].append(r)
    cols = ["reward", "code_cc_mean", "code_mi_mean", "code_duplication_ratio", "code_docstring_coverage", "code_ruff_violations", "code_security_total",
            "hyg_diff_size", "hyg_scratch_files_left", "hyg_baseline_tests_modified", "traj_n_agent_steps", "traj_n_test_runs", "traj_rework_ratio", "traj_error_rate", "traj_total_tokens"]
    rows = []
    for key, rs in sorted(groups.items()):
        rows.append([*key, len(rs), *[mean([r.get(c) for r in rs]) for c in cols]])
    return table(["agent", "model", "strategy", "n steps", *[c.replace("code_", "").replace("hyg_", "").replace("traj_", "") for c in cols]], rows)


def design_summary(step_rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in step_rows:
        groups[(r["agent_label"], r["model_label"], r["strategy"] or "-")].append(r)
    cols = ["code_cognitive_mean", "code_cognitive_max", "code_lcom4_mean", "code_fan_out_mean", "code_import_cycles",
            "code_defensive_density", "code_swallowed_exceptions", "code_identifier_length_mean", "code_dictionary_word_ratio",
            "code_magic_number_density", "code_test_assert_density", "code_n_third_party_imports",
            "ref_similarity", "ref_sloc_ratio", "ref_api_recall", "ref_api_extra_count", "ref_api_signature_mismatch"]
    rows = []
    for key, rs in sorted(groups.items()):
        rows.append([*key, len(rs), *[mean([r.get(c) for r in rs]) for c in cols]])
    return table(["agent", "model", "strategy", "n steps", *[c.replace("code_", "").replace("ref_", "ref ") for c in cols]], rows)


def maintainability_report(m: dict[str, Any]) -> str:
    if not m.get("predecessors"):
        return "_No derived (hand-off) trials found; run `yuka handoff compile` and a successor job first._"
    parts = ["### Maint(P → S): successor reward by predecessor", ""]
    succ = m["successors"]
    rows = []
    for p in m["predecessors"]:
        rows.append([p, *[f"{_fmt(m['matrix'][p][s]['mean'])} (n={m['matrix'][p][s]['n']})" if s in m["matrix"][p] else "–" for s in succ]])
    parts.append(table(["predecessor \\ successor", *succ], rows))
    parts += ["", "### MaintGap(P) = mean_S [Maint(human→S) − Maint(P→S)]", "",
              table(["predecessor", "gap", "n successors"], [[p, v["mean"], v["n_successors"]] for p, v in m["maint_gap"].items()])]
    parts += ["", "### SelfBias(P) = Maint(P→P) − mean_{S≠P} Maint(P→S)", "",
              table(["predecessor", "self", "others", "bias"], [[p, v["self"], v["others_mean"], v["bias"]] for p, v in m["self_bias"].items()])]
    parts += ["", "### Robustness(S): sensitivity of a successor to who wrote the code", "",
              table(["successor", "mean over P", "std over P", "n P"], [[s, v["mean_over_predecessors"], v["std_over_predecessors"], v["n_predecessors"]] for s, v in m["robustness"].items()])]
    if m["cost_tax"]:
        parts += ["", "### CostTax(P→S): successor tokens relative to human-written predecessor code", "",
                  table(["pair", "tokens", "human-base tokens", "tax"], [[k, v["successor_tokens"], v["human_base_tokens"], v["tax"]] for k, v in m["cost_tax"].items()])]
    if m["session_continuation"]:
        parts += ["", "### Session continuation: same trial (memory kept) vs fresh session on own code", "",
                  table(["agent", "same session", "n", "fresh session", "bonus"], [[a, v["same_session"], v["n"], v["fresh_session"], v["session_bonus"]] for a, v in m["session_continuation"].items()])]
    return "\n".join(parts)


BUDGET_EXITS = {"LimitsExceeded", "StepTokenBudgetExceeded", "MaxTurnsReached"}
ENDINGS = ["finished", "budget", "gave up", "clock", "error"]


def step_ending(row: dict[str, Any]) -> str:
    """What ended the agent's work on a step. ``clock``: Harbor's agent timeout, so the outcome moves with the
    server's load; ``budget``: the agent's own token or call limit (mini-swe-agent ``LimitsExceeded``, Terminus-2
    ``StepTokenBudgetExceeded`` / ``MaxTurnsReached``); ``gave up``: any other exit status the agent reported
    (format-error strikes, length retries, context overflow); ``error``: an exception without one."""
    exc, status = row.get("exception") or "", row.get("agent_exit") or ""
    if status == "AgentTimeout" or "AgentTimeoutError" in exc:
        return "clock"
    if status in BUDGET_EXITS:
        return "budget"
    if status and status != "Submitted":
        return "gave up"
    return "error" if exc else "finished"


def step_endings_summary(step_rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in step_rows:
        groups[(r["agent_label"], r["model_label"], r["strategy"] or "-", r["kind"])].append(r)
    rows = []
    for key, rs in sorted(groups.items()):
        cells = []
        for ending in ENDINGS:
            hit = [r for r in rs if (r.get("ending") or step_ending(r)) == ending]
            cells.append(f"{len(hit)} ({sum(1 for r in hit if (r.get('reward') or 0) >= 1.0)} passed)" if hit else "-")
        tokens = [r.get("output_tokens") for r in rs if r.get("output_tokens")]
        biggest = [r.get("traj_max_completion_tokens_per_call") for r in rs if r.get("traj_max_completion_tokens_per_call")]
        rows.append([*key, len(rs), *cells, max(tokens) if tokens else None, max(biggest) if biggest else None])
    return table(["agent", "model", "strategy", "kind", "n steps", *ENDINGS, "max output tokens in a step", "largest reply (tokens)"], rows)


def near_miss_summary(step_rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in step_rows:
        groups[(r["agent_label"], r["model_label"], r["strategy"] or "-", r["kind"])].append(r)
    rows = []
    for key, rs in sorted(groups.items()):
        full = sum(1 for r in rs if (r.get("reward") or 0) >= 1.0)
        new_ok = sum(1 for r in rs if (r.get("step_pass") or 0) >= 1.0)
        gave_up = Counter(r["agent_exit"] for r in rs if r.get("agent_exit") and r["agent_exit"] not in ("Submitted", "AgentTimeout"))
        retries = [r.get("length_retries") for r in rs if r.get("length_retries") is not None]
        retry_cell = f"{sum(retries)} in {sum(1 for x in retries if x)} steps" if retries else "-"
        rows.append([*key, len(rs), full / len(rs), new_ok / len(rs),
                     mean([r.get("step_pass_frac") for r in rs]), mean([r.get("regression_pass_frac") for r in rs]),
                     mean([r.get("n_failed_tests") for r in rs]),
                     ", ".join(f"{k} {v}" for k, v in sorted(gave_up.items())) or "-", retry_cell])
    return table(["agent", "model", "strategy", "kind", "n steps", "steps fully passed", "new tests all pass",
                  "mean step_pass_frac", "mean regression_pass_frac", "mean failed tests", "agent gave up (exit status: steps)",
                  "hidden length-retries"], rows)


def failed_tests_summary(step_rows: list[dict[str, Any]], top: int = 20) -> str:
    agent_rows = [r for r in step_rows if not r.get("is_human")]
    if not agent_rows:
        return "_No agent trials._"
    per_step: dict[tuple, set] = defaultdict(set)
    failing: dict[tuple, set] = defaultdict(set)
    cells_failing: dict[tuple, set] = defaultdict(set)
    for r in agent_rows:
        loc = (r["chain"], r["step"])
        per_step[loc].add(r["trial_name"])
        cell = (r["agent_label"], r["model_label"], r["strategy"] or "-")
        for test in r.get("failed_tests") or []:
            failing[(loc, test)].add(r["trial_name"])
            cells_failing[(loc, test)].add(cell)
    if not failing:
        return "_No failing hidden tests._"
    n_cells = len({(r["agent_label"], r["model_label"], r["strategy"] or "-") for r in agent_rows})
    ranked = sorted(failing.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:top]
    rows = []
    for (loc, test), trials in ranked:
        n_c = len(cells_failing[(loc, test)])
        note = "all cells – check spec" if n_c == n_cells and n_cells > 1 else ""
        rows.append([f"{loc[0]}/{loc[1]}", test.replace("|", "\\|"), f"{len(trials)}/{len(per_step[loc])}", f"{n_c}/{n_cells}", note])
    return table(["chain/step", "test", "trials failing", "cells failing", "note"], rows)
