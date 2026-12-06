"""Read the gridcalc probe results: how much stated behaviour does code miss that passed its hidden suites?

Input: probes.csv of `scripts/probe_steps.py jobs/*gridcalc*` (one row per run and step that left a workspace). On
gridcalc nearly every passing code base fails some probe check, so "has a fault" says little. This script grades it:
each failed check is put in one of three kinds,

    validation  an invalid reference, row, column or count that is accepted (a trailing newline, a non-ASCII letter)
    syntax      text that should be a syntax error and is accepted, or is rejected with the wrong exception
    behaviour   everything else: a wrong value, formula text, dependency, evaluation count or notification, a valid
                formula that is rejected, an exception where none is allowed

and the tables count code bases with a behaviour fault and the number of behaviours (`<step>/<group>`) they miss.
For the hand-off runs the inherited code is probed too (at the step it was taken from), which gives, per run, the
inherited failed checks that still fail afterwards and the checks of earlier steps that newly fail.

    uv run python scripts/gridcalc_quality.py analysis/quality-steps-gridcalc/probes.csv
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import statistics as st
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEPS = ["formulas", "recalc", "restructure"]
STRATEGY_JOB = "tsubame-strat-budget-gridcalc"
# the two checks the reference itself fails (`=SUM(` raises IndexError): inherited with every human-written hand-off
REFERENCE_FAILS = {"formulas/syntax_bad/open_call", "formulas/syntax_bad/unclosed_unknown"}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")


def kind(check: str) -> str:
    step, group, *rest = check.split("/")
    case = rest[0] if rest else ""
    if group == "refs" or (group == "graph" and case.startswith("invalid_references")) or (group == "args" and (case == "invalid" or case.startswith("column_"))):
        return "validation"
    if group in ("syntax_bad", "whitespace", "lost_syntax"):
        return "syntax"
    return "behaviour"


def failed(r: dict) -> set[str]:
    """Failed checks of a row; the model checks are only known by behaviour (`<step>/model`)."""
    return set(r["failed_checks"].split()) | {b for b in r["failed_behaviours"].split() if b.endswith("/model")}


def passed(r: dict) -> bool:
    return float(r["hidden_reward"] or 0) >= 1 and not r["probe_error"]


def summary(rs: list[dict]) -> str:
    ok = [r for r in rs if passed(r)]
    if not ok:
        return f"{len(ok)}/{len(rs)} | – | – | – | –"
    beh = [{c for c in failed(r) if kind(c) == "behaviour"} for r in ok]
    groups = [len({"/".join(c.split("/")[:2]) for c in b}) for b in beh]
    return (f"{len(ok)}/{len(rs)} | {sum(bool(failed(r)) for r in ok)}/{len(ok)} | {sum(bool(b) for b in beh)}/{len(ok)} | "
            f"{st.mean(groups):.1f} | {st.median(groups):g}")


HEAD = "passed hidden / runs | any probe check failed | a behaviour check failed | behaviours missed, mean | median"


def inherited(tasks: set[tuple[str, str]], cache: Path) -> dict[str, list[str]]:
    """Failed checks of the code each hand-off task hands over, probed at the step it was taken from."""
    known = json.loads(cache.read_text()) if cache.is_file() else {}

    def one(item) -> tuple[str, list[str]]:
        set_name, task = item
        ws = next((ROOT / "tasks/derived" / set_name / task).glob("steps/*/workdir/.yuka_handoff/workspace"))
        step = task.split("__")[1].removeprefix("from-")
        checks, error = probe_steps.probe("gridcalc", step, ws)
        return f"{set_name}/{task}", ["ERROR"] if error else sorted(k for k, ok in checks.items() if not ok)
    todo = [t for t in sorted(tasks) if f"{t[0]}/{t[1]}" not in known]
    with ThreadPoolExecutor(max_workers=6) as pool:
        known.update(pool.map(one, todo))
    cache.write_text(json.dumps(known, indent=1))
    return known


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probes", type=Path)
    args = ap.parse_args()
    rows = [r for r in csv.DictReader(args.probes.open()) if r["chain"] == "gridcalc"]
    out = ["# gridcalc: what the probe suite finds in code that passed its hidden suites", "",
           "Kinds of failed check: **validation** (an invalid reference, row, column or count is accepted), **syntax** (a syntax",
           "error is accepted or raised as the wrong exception), **behaviour** (everything else: a wrong value, text, dependency,",
           "count or notification, a valid formula rejected, an exception). A behaviour is a group of checks, `<step>/<group>`.", ""]

    # -- one agent does every step ------------------------------------------------------------------------------
    chain = [r for r in rows if not r["writer"] and r["experiment"] == STRATEGY_JOB]
    out += ["## One agent does every step (TSUBAME strategy pass), by strategy", "", f"| step | strategy | {HEAD} |", "|---|---|---|---|---|---|---|"]
    strategies = sorted({r["strategy"] for r in chain}, key=lambda g: (g != "vanilla", g))
    for step in STEPS:
        for g in [*strategies, "all"]:
            rs = [r for r in chain if r["step"] == step and (g == "all" or r["strategy"] == g)]
            out.append(f"| {step} | {g} | {summary(rs)} |")
    out.append("")

    # -- every stored code base ---------------------------------------------------------------------------------
    out += ["## Every stored run (chains and hand-offs, TSUBAME and prg)", "", f"| step | first step written by | {HEAD} |", "|---|---|---|---|---|---|---|"]
    for step in STEPS:
        for who, keep in (("the same agent (chain)", lambda r: not r["writer"]), ("human (hand-off)", lambda r: r["writer"] == "human"),
                          ("another agent run (hand-off)", lambda r: r["writer"] not in ("", "human"))):
            rs = [r for r in rows if r["step"] == step and keep(r)]
            if rs:
                out.append(f"| {step} | {who} | {summary(rs)} |")
    out.append("")

    # -- which behaviours ----------------------------------------------------------------------------------------
    ok = [r for r in rows if passed(r)]
    out += ["## Behaviours missed most often by passing code", "", "| after step | passing code bases | behaviour (code bases missing it) |", "|---|---|---|"]
    for step in STEPS:
        rs = [r for r in ok if r["step"] == step]
        c = Counter(b for r in rs for b in {"/".join(k.split("/")[:2]) + (" (validation)" if kind(k) == "validation" else " (syntax)" if kind(k) == "syntax" else "")
                                              for k in failed(r)})
        out.append(f"| {step} | {len(rs)} | " + ", ".join(f"{k} {v}" for k, v in c.most_common(14)) + " |")
    c = Counter(k for r in ok for k in failed(r) if kind(k) == "behaviour" and not k.endswith("/model"))
    out += ["", "Single behaviour checks failed by the most passing code bases (all steps pooled, " + str(len(ok)) + " code bases): "
            + ", ".join(f"`{k}` {v}" for k, v in c.most_common(16)) + ".", ""]

    # -- hand-offs: inherited faults ----------------------------------------------------------------------------
    ho = [r for r in rows if r["writer"]]
    set_of = {}
    for r in ho:
        cfg = json.loads((ROOT / "jobs" / r["job"] / r["trial"] / "config.json").read_text())
        set_of[r["job"], r["trial"]] = Path(cfg["task"]["path"]).parent.name.removeprefix("derived-")
    base = inherited({(set_of[r["job"], r["trial"]], r["task"]) for r in ho}, args.probes.parent / "inherited.json")
    out += ["## Hand-offs: what happens to the faults the successor inherits", "",
            "The inherited code is probed at the step it was taken from. Per run and successor step: how many of the inherited",
            "failed checks still fail, and how many checks of the inherited steps fail that passed on the inherited code",
            "(regressions the hidden suites did not see, when the run passed them). The reference fails two checks itself",
            "(`=SUM(` and `=FOO(1,` raise IndexError), so human-written code hands over those two.", "",
            "| inherited code | after step | runs passing every hidden suite | inherited failed checks, still failing / inherited | runs that repaired all of them | runs with a new failure in inherited behaviour |",
            "|---|---|---|---|---|---|"]
    for who, keep in (("human", lambda r: r["writer"] == "human"), ("agent", lambda r: r["writer"] != "human")):
        for step in STEPS[1:]:
            rs = [r for r in ho if keep(r) and r["step"] == step and passed(r)]
            still = total = repaired = with_base = regress = 0
            for r in rs:
                b = set(base[f"{set_of[r['job'], r['trial']]}/{r['task']}"])
                if "ERROR" in b:
                    continue
                first = STEPS.index(r["task"].split("__")[1].removeprefix("from-"))
                now = failed(r)
                # the model checks are one behaviour per step here, per aspect in `base`: compare them by step
                b = {k if "/model/" not in k else "/".join(k.split("/")[:2]) for k in b}
                old_steps = {k for k in now if STEPS.index(k.split("/")[0]) <= first}
                still += len(b & now)
                total += len(b)
                with_base += bool(b)
                repaired += bool(b) and not (b & now)
                regress += bool(old_steps - b)
            if rs:
                out.append(f"| {who} | {step} | {len(rs)} | {still}/{total} | {repaired}/{with_base} | {regress}/{len(rs)} |")
    out.append("")
    (args.probes.parent / "gridcalc.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
