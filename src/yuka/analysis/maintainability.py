"""Cross-agent maintainability metrics.

Vocabulary (P = predecessor who wrote the code, S = successor asked to extend it):

* ``Maint(P -> S)``      mean successor reward on derived tasks whose snapshot came from P.
* ``HumanBase(S)``       ``Maint(human -> S)``: successor on the reference solution.
* ``MaintGap(P)``        mean over S of ``HumanBase(S) - Maint(P -> S)``. Positive = P's code
                         is harder for others to extend than the human reference.
* ``SelfBias(P)``        ``Maint(P -> P) - mean_{S != P} Maint(P -> S)``. Positive = P's code is
                         idiosyncratically easier for P itself (same model/agent) to continue.
* ``Robustness(S)``      mean and std over P of ``Maint(P -> S)``: how sensitive S is to who
                         wrote the code it inherits.
* ``CostTax(P -> S)``    successor tokens / successor tokens on human code (same S).
* ``SessionCont(A)``     reward of A continuing *its own* chain in the same Harbor trial
                         (step k+1 of a multi-step trial) vs ``Maint(A -> A)`` which starts a
                         fresh session on the same code: isolates the value of session memory.

All means are over (chain, boundary, attempt). Rows with exceptions are kept but flagged;
pass ``exclude_errors=True`` to drop them.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .stats import bootstrap_ci, mean, std, wilson

HUMAN = "human"


def _agg(values: list[float]) -> dict[str, Any]:
    vals = [v for v in values if v is not None]
    successes = sum(1 for v in vals if v >= 1.0)
    return {
        "n": len(vals), "mean": mean(vals), "std": std(vals),
        "ci95": bootstrap_ci(vals) if len(vals) >= 5 else wilson(successes, len(vals)),
    }


def build(step_rows: list[dict[str, Any]], *, exclude_errors: bool = False) -> dict[str, Any]:
    """``step_rows`` are the per-(trial, step) rows produced by ``analysis.run``."""
    rows = [r for r in step_rows if not (exclude_errors and r.get("exception"))]
    # Successor outcomes on derived tasks: first successor step only (the hand-off step).
    pair_rewards: dict[tuple[str, str], list[float]] = defaultdict(list)
    pair_tokens: dict[tuple[str, str], list[float]] = defaultdict(list)
    pair_steps: dict[tuple[str, str], list[float]] = defaultdict(list)
    by_chain: dict[tuple[str, int, str, str], list[float]] = defaultdict(list)
    session_cont: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r["kind"] == "derived" and r["step_index"] == 0:
            key = (r["predecessor_label"], r["successor_label"])
            pair_rewards[key].append(r["reward"] if r["reward"] is not None else 0.0)
            if r.get("traj_total_tokens") is not None:
                pair_tokens[key].append(r["traj_total_tokens"])
            if r.get("traj_n_agent_steps") is not None:
                pair_steps[key].append(r["traj_n_agent_steps"])
            by_chain[(r["chain"], r.get("boundary") or 0, *key)].append(r["reward"] or 0.0)
        elif r["kind"] == "chain" and r["step_index"] >= 1 and not r.get("is_human"):
            # The agent continuing its own earlier step inside one trial.
            session_cont[r["successor_label"]].append(r["reward"] if r["reward"] is not None else 0.0)
    predecessors = sorted({p for p, _ in pair_rewards})
    successors = sorted({s for _, s in pair_rewards})
    matrix = {p: {s: _agg(pair_rewards[(p, s)]) for s in successors if (p, s) in pair_rewards} for p in predecessors}
    human_base = {s: matrix.get(HUMAN, {}).get(s, {}).get("mean") for s in successors}

    gap: dict[str, Any] = {}
    self_bias: dict[str, Any] = {}
    for p in predecessors:
        if p == HUMAN:
            continue
        diffs = [human_base[s] - matrix[p][s]["mean"] for s in matrix[p] if human_base.get(s) is not None and matrix[p][s]["mean"] is not None]
        gap[p] = {"mean": mean(diffs), "n_successors": len(diffs)}
        own = matrix[p].get(p, {}).get("mean")
        others = [matrix[p][s]["mean"] for s in matrix[p] if s != p and matrix[p][s]["mean"] is not None]
        self_bias[p] = {"self": own, "others_mean": mean(others), "bias": (own - mean(others)) if own is not None and others else None}
    robustness = {}
    for s in successors:
        vals = [matrix[p][s]["mean"] for p in predecessors if s in matrix.get(p, {}) and matrix[p][s]["mean"] is not None]
        robustness[s] = {"mean_over_predecessors": mean(vals), "std_over_predecessors": std(vals), "n_predecessors": len(vals)}
    cost_tax = {}
    for (p, s), toks in pair_tokens.items():
        base = pair_tokens.get((HUMAN, s))
        if base and toks and p != HUMAN:
            cost_tax[f"{p} -> {s}"] = {"successor_tokens": mean(toks), "human_base_tokens": mean(base), "tax": mean(toks) / mean(base) if mean(base) else None}
    session = {}
    for a, vals in session_cont.items():
        fresh = matrix.get(a, {}).get(a, {}).get("mean")
        session[a] = {"same_session": mean(vals), "n": len(vals), "fresh_session": fresh,
                      "session_bonus": (mean(vals) - fresh) if fresh is not None and vals else None}
    per_chain = [{"chain": c, "boundary": b, "predecessor": p, "successor": s, **_agg(v)} for (c, b, p, s), v in sorted(by_chain.items())]
    return {
        "predecessors": predecessors, "successors": successors, "matrix": matrix,
        "human_base": human_base, "maint_gap": gap, "self_bias": self_bias, "robustness": robustness,
        "cost_tax": cost_tax, "session_continuation": session, "per_chain": per_chain,
        "steps_matrix": {f"{p} -> {s}": mean(v) for (p, s), v in pair_steps.items()},
    }


def predictors(step_rows: list[dict[str, Any]], derived_rows: list[dict[str, Any]], metrics: list[str]) -> dict[str, Any]:
    """Which predecessor code metrics predict successor success?

    For every predecessor (trial, boundary) with at least one successor outcome, pair the
    code metrics of the predecessor step at that boundary with the mean successor reward and
    report Spearman correlations. Needs enough predecessors to be meaningful (n >= 8).
    """
    from .stats import spearman

    # Successor outcomes keyed by (predecessor trial, boundary); boundary b hands over the
    # workspace after predecessor step index b-1, so only that step's metrics are paired.
    succ: dict[tuple[str, int], list[float]] = defaultdict(list)
    for r in derived_rows:
        if r["kind"] == "derived" and r["step_index"] == 0 and r.get("predecessor_trial") and r.get("boundary"):
            succ[(r["predecessor_trial"], int(r["boundary"]))].append(r["reward"] or 0.0)
    xs: dict[str, list[float]] = defaultdict(list)
    ys: list[float] = []
    for r in step_rows:
        key = (r["trial_name"], int(r.get("step_index") or 0) + 1)
        if r["kind"] != "chain" or key not in succ:
            continue
        y = mean(succ[key])
        if y is None:
            continue
        ys.append(y)
        for m in metrics:
            xs[m].append(r.get(m))
    return {"n": len(ys), "spearman": {m: spearman(xs[m], ys) for m in metrics}}
