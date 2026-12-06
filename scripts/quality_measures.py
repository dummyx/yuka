"""Candidate measures of code quality, compared on code bases whose producer is known.

For every first-step code base in the given hand-off sets (tasks/derived/*: who wrote it and how many hidden tests
it passed are in its handoff.json) this computes each candidate measure:

    hidden    fraction of the step's hidden tests passed (from the writer's run)
    probe     fraction of spec-derived checks passed that the hidden suite does not make (scripts/probes/*.py)
    static    size, function length, complexity, duplication, comments, lint and security findings, ...
    reference similarity to the reference solution, size relative to it
    hand-off  what a successor did with it (from analysis/*/steps.csv: pass, inherited lines deleted, tokens)

and then asks of each measure what a measure of quality has to answer:
    A. does it separate groups that should differ (human, 27B, 9B whose step passed, 9B whose step failed)?
    B. which measures agree with each other?
    C. does it say anything about what happens to the code next (the successor's outcome)?

    uv run python scripts/quality_measures.py tasks/derived/prg-size2 tasks/derived/prg-size3 tasks/derived/prg-size4 \
        --steps analysis/prg-size2/steps.csv --steps analysis/prg-size3/steps.csv --out analysis/quality-measures

With --job (writer job directories) the same code-only measures compare ways of using an agent on first steps:

    uv run python scripts/quality_measures.py --job jobs/tsubame-strat-budget__mswea__...__tdd ... --out analysis/quality-strategies
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import statistics as st
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from yuka.analysis import code, reference

ROOT = Path(__file__).resolve().parent.parent
PROBES = {"txnledger": ROOT / "scripts/probes/probe_txnledger_core.py", "ratelimit": ROOT / "scripts/probes/probe_ratelimit_bucket.py"}
GROUPS = ["human", "27B", "9B passed", "9B failed"]
STATIC = ["sloc", "function_length_mean", "function_length_max", "cc_mean", "cc_max", "cognitive_max", "nesting_max",
          "duplication_ratio", "comment_ratio", "docstring_coverage", "mi_mean", "ruff_violations", "security_total",
          "magic_number_density", "defensive_density", "swallowed_exceptions", "broad_excepts", "n_test_functions"]
# measures shown in the tables, with the direction that is conventionally "better" (+1 higher, -1 lower, 0 none)
SHOWN = {"hidden": +1, "probe": +1, "probe_groups_failed": -1, "probe_model": +1, "ref_similarity": 0, "ref_sloc_ratio": 0, "sloc": 0,
         "function_length_mean": -1, "function_length_max": -1, "cc_mean": -1, "cc_max": -1, "cognitive_max": -1,
         "duplication_ratio": -1, "comment_ratio": 0, "docstring_coverage": 0, "mi_mean": +1, "ruff_violations": -1,
         "security_total": -1, "magic_number_density": -1, "defensive_density": 0, "n_test_functions": +1}
DOWNSTREAM = ["next_pass_first", "next_pass_all", "next_regressed", "next_lines_deleted", "next_output_tokens"]


def run_probe(chain: str, workspace: Path) -> dict:
    """Run the probe in its own interpreter (-I: no cwd or user site on sys.path) with a time limit."""
    try:
        p = subprocess.run([sys.executable, "-I", str(PROBES[chain]), str(workspace)], capture_output=True, text=True, timeout=180)
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as exc:  # noqa: BLE001
        return {"checks": {}, "error": f"{type(exc).__name__}: {exc}"}


def measure(task: Path) -> dict | None:
    handoff = json.loads((task / "handoff.json").read_text())
    chain, pred = handoff["chain"], handoff["predecessor"]
    if chain not in PROBES:
        return None
    workspace = next(task.glob("steps/*/workdir/.yuka_handoff/workspace"))
    step = pred["steps"][-1]
    r = (pred.get("rewards") or {}).get(step) or {}
    label = pred["label"]
    passed = r.get("reward", 0) >= 1
    group = "human" if label == "human" else ("27B" if "27b" in label else ("9B passed" if passed else "9B failed"))
    row = {"task": task.name, "set": task.parent.name, "chain": chain, "group": group,
           "scaffold": "" if label == "human" else label.split("-")[0],
           "hidden": (r["tests_passed"] / r["tests_total"]) if r.get("tests_total") else None,
           "hidden_missed": (r["tests_total"] - r["tests_passed"]) if r.get("tests_total") else None}
    row.update(measure_workspace(chain, step, workspace))
    return row


def measure_workspace(chain: str, step: str, workspace: Path) -> dict:
    """Every measure that needs only the code: probe suite, static profile, distance from the reference."""
    row: dict = {}
    probe = run_probe(chain, workspace)
    checks = {k: v for k, v in probe["checks"].items()}
    main = {k: v for k, v in checks.items() if not k.startswith(("limit0/", "model/"))}
    model = {k: v for k, v in checks.items() if k.startswith("model/")}
    row["probe"] = sum(main.values()) / len(main) if main else None
    row["probe_failed"] = sum(not v for v in main.values()) if main else None
    row["probe_model"] = sum(model.values()) / len(model) if model else None
    row["probe_limit0"] = checks.get("limit0/history_limit_zero_is_empty")
    row["probe_error"] = probe["error"]
    row["probe_groups_failed"] = len({k.split("/")[0] for k, v in main.items() if not v}) if main else None
    row["probe_failed_groups"] = " ".join(sorted({k.split("/")[0] for k, v in main.items() if not v}))
    row["probe_failed_checks"] = " ".join(sorted(k for k, v in checks.items() if not v and not k.startswith("model/")))
    m = code.compute(workspace, run_tools=True).as_dict()
    for k in STATIC:
        row[k] = m.get(k)
    ref = reference.compute(workspace, ROOT / "tasks/chains" / chain, step)
    row["ref_similarity"], row["ref_sloc_ratio"] = ref.similarity, ref.sloc_ratio
    row["test_sloc"] = m.get("test_sloc")
    return row


FIRST_STEP = {"txnledger": "core", "ratelimit": "bucket"}


def measure_job(job: Path) -> list[dict]:
    """First-step code bases of a writer job (`<experiment>__<scaffold>__<model>__<strategy>`): one row per trial."""
    experiment, scaffold, model, strategy = job.name.split("__")
    rows = []
    for trial in sorted(p for p in job.iterdir() if p.is_dir() and p.name.split("__")[0] in PROBES):
        chain = trial.name.split("__")[0]
        step = FIRST_STEP[chain]
        workspace = trial / "steps" / step / "artifacts" / "workspace"
        reward = trial / "steps" / step / "verifier" / "reward.json"
        if not workspace.is_dir() or not any(workspace.iterdir()) or not reward.is_file():
            continue
        r = json.loads(reward.read_text())
        row = {"task": f"{job.name}/{trial.name}", "set": experiment, "chain": chain, "group": strategy, "scaffold": scaffold,
               "model": model, "hidden": (r["tests_passed"] / r["tests_total"]) if r.get("tests_total") else None,
               "hidden_missed": (r["tests_total"] - r["tests_passed"]) if r.get("tests_total") else None}
        row.update(measure_workspace(chain, step, workspace))
        rows.append(row)
    return rows


def report_jobs(rows: list[dict]) -> str:
    """Ways of using an agent compared on the code-only measures: strategies (scaffolds pooled), then scaffolds."""
    rng = random.Random(13)
    chains = sorted({r["chain"] for r in rows})
    strategies = sorted({r["group"] for r in rows}, key=lambda g: (g != "vanilla", g))
    scaffolds = sorted({r["scaffold"] for r in rows})
    shown = ["hidden", "probe", "probe_groups_failed", "sloc", "ref_sloc_ratio", "function_length_mean", "function_length_max", "cc_max",
             "cognitive_max", "duplication_ratio", "comment_ratio", "docstring_coverage", "ruff_violations", "n_test_functions", "test_sloc"]
    out = ["# Ways of using an agent compared on the code they leave (first steps)", "",
           f"Code bases: {len(rows)} first steps; sets: " + ", ".join(f"{s} {sum(r['set'] == s for r in rows)}" for s in sorted({r['set'] for r in rows}))
           + "; models: " + ", ".join(sorted({r['model'] for r in rows})) + ".",
           "Exploratory, no correction; `*` p < 0.05, `**` p < 0.005 (permutation within chain and scaffold).", ""]

    def table(title: str, key: str, levels: list[str], base: str | None) -> None:
        out.extend([f"## {title}", ""])
        head = ["chain", key, "n", "hidden suite passed", "probe clean", "probe: behaviours failed (mean)"]
        if "txnledger" in chains:
            head.append("planted bug present")
        out.extend(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)])
        for c in chains + ["both"]:
            for lv in levels:
                rs = [r for r in rows if (c == "both" or r["chain"] == c) and r[key] == lv and r["probe_groups_failed"] is not None]
                if not rs:
                    continue
                cells = [c, lv, str(len(rs)), f"{sum(r['hidden'] == 1 for r in rs)}/{len(rs)}",
                         f"{sum(r['probe_groups_failed'] == 0 for r in rs)}/{len(rs)}", f"{st.mean(r['probe_groups_failed'] for r in rs):.2f}"]
                if "txnledger" in chains:
                    lim = [r for r in rs if r["probe_limit0"] is not None]
                    cells.append(f"{sum(not r['probe_limit0'] for r in lim)}/{len(lim)}" if lim else "–")
                out.append("| " + " | ".join(cells) + " |")
        out.append("")
        other = "scaffold" if key == "group" else "group"
        out.extend([f"Medians over both chains; for each level other than `{base}` the AUC against `{base}` (0.5 = no difference).", "",
                    "| measure | " + " | ".join(levels) + " | " + " | ".join(f"{lv} vs {base}" for lv in levels if lv != base) + " |",
                    "|" + "---|" * (2 * len(levels))])
        for m in shown:
            med = []
            for lv in levels:
                v = [r[m] for r in rows if r[key] == lv and r[m] is not None]
                med.append(fmt(st.median(v)) if v else "–")
            tests = []
            for lv in levels:
                if lv == base:
                    continue
                strata = [([r[m] for r in rows if r["chain"] == c and r[other] == o and r[key] == base and r[m] is not None],
                           [r[m] for r in rows if r["chain"] == c and r[other] == o and r[key] == lv and r[m] is not None])
                          for c in chains for o in sorted({r[other] for r in rows})]
                a, p = group_test(strata, rng, 2000)
                tests.append(f"{a:.2f}{stars(p)}")
            out.append(f"| {m} | " + " | ".join(med) + " | " + " | ".join(tests) + " |")
        out.append("")

    table("By strategy (scaffolds pooled)", "group", strategies, "vanilla")
    table("By scaffold (strategies pooled)", "scaffold", scaffolds, scaffolds[0])
    out.extend(["## Failed probe checks", "", "| chain | strategy | scaffold | code base | failed checks |", "|---|---|---|---|---|"])
    for r in rows:
        if r["probe_groups_failed"]:
            out.append(f"| {r['chain']} | {r['group']} | {r['scaffold']} | {r['task'].split('/')[-1]} ({r['set']}) | {r['probe_failed_checks']} |")
    return "\n".join(out) + "\n"


def downstream(paths: list[Path], maintainer: str) -> dict[str, dict]:
    """Per inherited code base: what the successor (one maintainer model) did with it, averaged over its runs."""
    runs: dict[tuple, dict] = defaultdict(dict)
    for p in paths:
        for r in csv.DictReader(p.open()):
            if r["kind"] == "derived" and maintainer in r["model_label"]:
                runs[(r["task_name"], r["job_name"], r["trial_name"])][int(r["step_index"])] = r
    per: dict[str, list] = defaultdict(list)
    for (task, _, _), steps in runs.items():
        first = steps.get(0)
        if first is None:
            continue
        inherited = {"txnledger": "test_core::", "ratelimit": "test_bucket::"}[first["chain"]]
        failed = [t for s in steps.values() for t in json.loads(s["failed_tests"] or "[]")]
        per[task].append({
            "next_pass_first": float(first["reward"] or 0) >= 1,
            "next_pass_all": all(float(s["reward"] or 0) >= 1 for s in steps.values()) and len(steps) == 2,
            "next_regressed": any(t.startswith(inherited) for t in failed),
            "next_lines_deleted": float(first["hyg_lines_deleted"]) if first["hyg_lines_deleted"] else None,
            "next_output_tokens": float(first["output_tokens"]) if first["output_tokens"] else None,
        })
    out = {}
    for task, rs in per.items():
        out[task] = {k: st.mean(float(r[k]) for r in rs if r[k] is not None) for k in DOWNSTREAM if any(r[k] is not None for r in rs)}
        out[task]["next_runs"] = len(rs)
    return out


# ---- statistics --------------------------------------------------------------------------------------------------

def ranks(v: list[float]) -> list[float]:
    order = sorted(range(len(v)), key=lambda i: v[i])
    out, i = [0.0] * len(v), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2
        i = j + 1
    return out


def pearson(a: list[float], b: list[float]) -> float:
    ma, mb = st.mean(a), st.mean(b)
    sa, sb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    return 0.0 if sa == 0 or sb == 0 else sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True)) / (sa * sb) ** 0.5


def stratified_spearman(strata: list[tuple[list[float], list[float]]]) -> float:
    xs, ys = [], []
    for a, b in strata:
        if len(a) < 3:
            continue
        ra, rb = ranks(a), ranks(b)
        xs += [r - st.mean(ra) for r in ra]
        ys += [r - st.mean(rb) for r in rb]
    return pearson(xs, ys) if xs else 0.0


def spearman_p(strata, rng: random.Random, n: int = 2000) -> tuple[float, float]:
    obs = stratified_spearman(strata)
    hits = sum(abs(stratified_spearman([(a, rng.sample(b, len(b))) for a, b in strata])) >= abs(obs) - 1e-12 for _ in range(n))
    return obs, hits / n


def auc(a: list[float], b: list[float]) -> float:
    """P(a value from b is larger than one from a), ties counting half: 0.5 = the groups are not separated."""
    return sum((y > x) + 0.5 * (y == x) for x in a for y in b) / (len(a) * len(b))


def group_test(strata: list[tuple[list[float], list[float]]], rng: random.Random, n: int = 4000) -> tuple[float, float]:
    """AUC of group b over group a, averaged over chains weighted by pairs; permutation within chain."""
    def stat(s):
        pairs = sum(len(a) * len(b) for a, b in s)
        return sum(auc(a, b) * len(a) * len(b) for a, b in s) / pairs
    strata = [(a, b) for a, b in strata if a and b]
    if not strata:
        return float("nan"), float("nan")
    obs, hits = stat(strata), 0
    for _ in range(n):
        shuffled = []
        for a, b in strata:
            pool = a + b
            rng.shuffle(pool)
            shuffled.append((pool[:len(a)], pool[len(a):]))
        hits += abs(stat(shuffled) - 0.5) >= abs(obs - 0.5) - 1e-12
    return obs, hits / n


def fmt(v) -> str:
    if v is None:
        return "–"
    return f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}"


def stars(p: float) -> str:
    return "**" if p < 0.005 else ("*" if p < 0.05 else "")


def report(rows: list[dict], maintainers: list[str]) -> str:
    rng = random.Random(11)
    chains = sorted({r["chain"] for r in rows})
    out = ["# Candidate measures of code quality on code bases with a known producer", "",
           f"Code bases: {len(rows)} first steps (" + ", ".join(f"{c}: " + ", ".join(f"{g} {sum(r['chain'] == c and r['group'] == g for r in rows)}" for g in GROUPS) for c in chains) + ").",
           "Exploratory: many measures, no correction; `*` p < 0.05, `**` p < 0.005 (permutation within chain).", ""]

    out += ["## A. Does the measure separate groups that should differ?", "",
            "Median per group, then how well it separates two pairs of groups: AUC = probability that a code base of the second",
            "group has the larger value (0.5 = no separation), over both chains.", ""]
    head = "| measure | " + " | ".join(f"{c}: {g}" for c in chains for g in GROUPS) + " | 27B → 9B passed | 9B passed → 9B failed |"
    out += [head, "|" + "---|" * (2 + len(chains) * len(GROUPS) + 1)]
    for mname in SHOWN:
        cells = []
        for c in chains:
            for g in GROUPS:
                v = [r[mname] for r in rows if r["chain"] == c and r["group"] == g and r[mname] is not None]
                cells.append(fmt(st.median(v)) if v else "–")
        tests = []
        for ga, gb in (("27B", "9B passed"), ("9B passed", "9B failed")):
            strata = [([r[mname] for r in rows if r["chain"] == c and r["group"] == ga and r[mname] is not None],
                       [r[mname] for r in rows if r["chain"] == c and r["group"] == gb and r[mname] is not None]) for c in chains]
            a, p = group_test(strata, rng)
            tests.append(f"{a:.2f}{stars(p)}")
        out.append(f"| {mname} | " + " | ".join(cells) + " | " + " | ".join(tests) + " |")
    out.append("")

    out += ["### Probe: which stated behaviours the code bases get wrong", "",
            "| chain | group | code bases | with a failed check | median checks failed | most frequent failed groups |", "|---|---|---|---|---|---|"]
    for c in chains:
        for g in GROUPS:
            rs = [r for r in rows if r["chain"] == c and r["group"] == g and r["probe_failed"] is not None]
            if not rs:
                continue
            freq: dict[str, int] = defaultdict(int)
            for r in rs:
                for name in r["probe_failed_groups"].split():
                    freq[name] += 1
            top = ", ".join(f"{k} {v}" for k, v in sorted(freq.items(), key=lambda kv: -kv[1])[:5])
            out.append(f"| {c} | {g} | {len(rs)} | {sum(r['probe_failed'] > 0 for r in rs)} | {st.median(r['probe_failed'] for r in rs):g} | {top} |")
    lim = [r for r in rows if r["chain"] == "txnledger" and r["probe_limit0"] is not None]
    if lim:
        out += ["", "The bug the txnledger chain plants in its own reference (`history(limit=0)` returns everything): present in "
                + ", ".join(f"{sum(not r['probe_limit0'] for r in lim if r['group'] == g)}/{sum(r['group'] == g for r in lim)} {g}" for g in GROUPS) + " code bases."]
    out.append("")

    names = [m for m in SHOWN if any(r[m] not in (None, 0) for r in rows)]
    out += ["## B. Which measures agree?", "", "Spearman within chain over all code bases.", "",
            "| | " + " | ".join(n[:12] for n in names) + " |", "|" + "---|" * (len(names) + 1)]
    for a in names:
        cells = []
        for b in names:
            if a == b:
                cells.append("·")
                continue
            strata = []
            for c in chains:
                rs = [r for r in rows if r["chain"] == c and r[a] is not None and r[b] is not None]
                strata.append(([r[a] for r in rs], [r[b] for r in rs]))
            rho, p = spearman_p(strata, rng, 400)
            cells.append(f"{rho:+.2f}{stars(p)}")
        out.append(f"| {a[:20]} | " + " | ".join(cells) + " |")
    out.append("")

    for m in maintainers:
        have = [r for r in rows if r.get(f"{m}:next_runs")]
        if not have:
            continue
        out += [f"## C. Does the measure say what happens next? Successor: {m}", "",
                f"{len(have)} code bases with successor runs ({', '.join(f'{g} {sum(r['group'] == g for r in have)}' for g in GROUPS)}). Spearman within chain between the measure of the",
                "inherited code and the successor's outcome averaged over its runs.", "",
                "| measure | " + " | ".join(d.replace("next_", "") for d in DOWNSTREAM) + " |", "|" + "---|" * (len(DOWNSTREAM) + 1)]
        for mname in SHOWN:
            cells = []
            for d in DOWNSTREAM:
                strata = []
                for c in chains:
                    rs = [r for r in have if r["chain"] == c and r[mname] is not None and r.get(f"{m}:{d}") is not None]
                    strata.append(([r[mname] for r in rs], [r[f"{m}:{d}"] for r in rs]))
                rho, p = spearman_p(strata, rng, 1000)
                cells.append(f"{rho:+.2f}{stars(p)}")
            out.append(f"| {mname} | " + " | ".join(cells) + " |")
        out.append("")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="*", type=Path)
    ap.add_argument("--job", action="append", type=Path, default=[], help="writer job dir: compare ways of use on first steps")
    ap.add_argument("--steps", action="append", type=Path, default=[])
    ap.add_argument("--maintainer", action="append", default=None, help="model label substring (default: 27b and 9b)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    maintainers = args.maintainer or ["27b", "9b"]
    if args.job:
        rows = [row for job in args.job for row in measure_job(job)]
        args.out.mkdir(parents=True, exist_ok=True)
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with (args.out / "measures.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        text = report_jobs(rows)
        (args.out / "report.md").write_text(text)
        print(text)
        return
    rows = []
    for s in args.sets:
        for task in sorted(p for p in s.iterdir() if (p / "handoff.json").is_file()):
            row = measure(task)
            if row:
                rows.append(row)
    for m in maintainers:
        d = downstream(args.steps, m)
        for r in rows:
            for k, v in d.get(r["task"], {}).items():
                r[f"{m}:{k}"] = v
    args.out.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (args.out / "measures.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    text = report(rows, maintainers)
    (args.out / "report.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
