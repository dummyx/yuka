"""E54 paired evaluation. Run after all 80 temporal blocks have ended."""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

from prg.audit_sampling import BLOCKS, ROOT, schedule

from yuka.analysis import code
from yuka.analysis.loader import StepRecord
from yuka.analysis.report import step_ending


def candidate(trial: Path) -> dict:
    data = json.loads((trial / "result.json").read_text())
    step = next((s for s in data.get("step_results") or [] if s["step_name"] == "audit"), {})
    folder = trial / "steps/audit"
    exit_status = StepRecord(name="audit", index=0, agent_dir=folder / "agent").agent_exit()
    ending = step_ending({"agent_exit": exit_status,
                          "exception": (step.get("exception_info") or {}).get("exception_type")}) if step else "no step"
    ws = folder / "artifacts/workspace"
    metrics = code.compute(ws, run_tools=True) if ws.is_dir() else None
    return dict(trial=trial.name, started=data["started_at"], ending=ending,
                has_code=bool(metrics and metrics.sloc), lint=metrics.ruff_violations if metrics else None,
                duplication=metrics.duplication_ratio if metrics else None,
                tokens=(step.get("agent_result") or {}).get("n_output_tokens"))


def rank(row):
    return (row["ending"] != "finished", not row["has_code"],
            row["lint"] if row["lint"] is not None else math.inf,
            row["duplication"] if row["duplication"] is not None else math.inf,
            row["started"], row["trial"])


def upper_binomial(k: int, n: int, tail: float) -> float:
    """One-sided Clopper–Pearson upper limit, inverting the binomial lower tail."""
    if k == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        cdf = sum(math.comb(n, i) * mid**i * (1 - mid)**(n-i) for i in range(k+1))
        if cdf > tail:
            lo = mid
        else:
            hi = mid
    return hi


def paired_tests(wins: int, losses: int, n: int) -> tuple[float, float, float]:
    discordant = wins + losses
    tail = sum(math.comb(discordant, i) for i in range(min(wins, losses) + 1)) / 2**discordant
    def lower(k):
        return 1 - upper_binomial(n - k, n, 0.0125)
    return (min(1.0, 2 * tail),
            lower(wins) - upper_binomial(losses, n, 0.0125),
            upper_binomial(wins, n, 0.0125) - lower(losses))


def readout(jobs: Path, out: Path) -> None:
    roster = list(schedule())
    records = {}
    for _, _, name in roster:
        job = jobs / name
        trials = sorted(p.parent for p in job.glob("*/result.json"))
        if len(trials) != 2 or not (job / "result.json").is_file():
            raise ValueError(f"{name} incomplete. E54 requires all {BLOCKS} blocks before selection.")
        records[name] = trials
    out.mkdir(parents=True, exist_ok=True)
    choices = []
    for block, arm, name in roster:
        attempts = sorted((candidate(p) for p in records[name]), key=rank)
        choices.append(dict(block=block, arm=arm, job=name, selected=attempts[0]["trial"], attempts=attempts))
    manifest = out / "selection.json"
    frozen = json.dumps(choices, indent=2, allow_nan=False) + "\n"
    if manifest.exists():
        if manifest.read_text() != frozen:
            raise ValueError(f"selection differs from {manifest}")
    else:
        with manifest.open("x") as stream:
            stream.write(frozen)

    pairs = {}
    wins = losses = missing = 0
    lower_sum = upper_sum = 0
    endings = {"vanilla": Counter(), "tdd": Counter()}
    costs = {"vanilla": [], "tdd": []}
    for item in choices:
        arm = item["arm"]
        endings[arm].update(a["ending"] for a in item["attempts"])
        tokens = [a["tokens"] for a in item["attempts"]]
        costs[arm].append(sum(tokens) if None not in tokens else None)
        reward = jobs / item["job"] / item["selected"] / "steps/audit/verifier/reward.json"
        val = json.loads(reward.read_text()).get("reward") if reward.is_file() else None
        pairs.setdefault(item["block"], {})[arm] = None if val is None else int(float(val) >= 1)
    with (out / "pairs.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["block", "tdd", "vanilla"])
        writer.writeheader()
        for block, pair in pairs.items():
            writer.writerow(dict(block=block, **pair))
            tdd, vanilla = pair["tdd"], pair["vanilla"]
            lower_sum += (0 if tdd is None else tdd) - (1 if vanilla is None else vanilla)
            upper_sum += (1 if tdd is None else tdd) - (0 if vanilla is None else vanilla)
            if None in pair.values():
                missing += 1
            else:
                wins += pair["tdd"] > pair["vanilla"]
                losses += pair["tdd"] < pair["vanilla"]
    n = BLOCKS - missing
    lines = ["# E54 paired correctness comparison", "",
             f"Complete blocks {n}/{BLOCKS}. TDD-only passes {wins}. Vanilla-only passes {losses}.",
             f"Bounds for the difference over all {BLOCKS} blocks with missing outcomes assigned either way "
             f"[{lower_sum/BLOCKS:.4f}, {upper_sum/BLOCKS:.4f}]."]
    if n:
        p, lo, hi = paired_tests(wins, losses, n)
        lines.extend(["", f"Complete-pair difference {(wins-losses)/n:+.4f}. Two-sided permutation p {p:.6g}. "
                      f"Paired TOST bounds [{lo:.4f}, {hi:.4f}] against ±0.15.",
                      f"Directional superiority supported: {not missing and wins > losses and p <= 0.025}. "
                      f"Equivalence supported: {not missing and lo > -0.15 and hi < 0.15}."])
    for arm in ("tdd", "vanilla"):
        values = [v for v in costs[arm] if v is not None]
        available = [pair[arm] for pair in pairs.values() if pair[arm] is not None]
        lines.append(f"\n{arm}: {sum(available)}/{len(available)} selected changes passed. "
                     f"{sum(values):,} output tokens over {len(values)}/{BLOCKS} attempt pairs with "
                     f"complete usage. Attempt endings {dict(endings[arm])}.")
    (out / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    parser.add_argument("--out", type=Path, default=ROOT / "analysis/prg-audit-sampling")
    args = parser.parse_args()
    readout(args.jobs, args.out)
