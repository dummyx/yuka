"""One table per configuration from several matrix_profile.py tables whose chains have different numbers of runs.

matrix_profile.py averages over chain runs, so a chain with more runs weighs more. Here every layer is first
averaged within a chain and the chains then count equally. Description only: nothing is tested.

    uv run python scripts/profile_combine.py analysis/quality-profile-existing/profile_chains.csv \
        analysis/quality-profile-existing/profile_gridcalc.csv --out analysis/quality-profile-existing/profile.md
"""
from __future__ import annotations

import argparse
import csv
import statistics as st
from pathlib import Path

LAYERS = [  # column, header, format, scale
    ("all_pass", "every step passed", "{:.2f}", 1),
    ("step_share", "steps passed", "{:.2f}", 1),
    ("missed", "behaviours missed", "{:.2f}", 1),
    ("tests", "mutants their tests detect", "{:.2f}", 1),
    ("function_length_mean", "function length", "{:.1f}", 1),
    ("cc_mean", "complexity", "{:.1f}", 1),
    ("duplication_ratio", "duplication", "{:.3f}", 1),
    ("ruff_violations", "lint findings", "{:.1f}", 1),
    ("tokens", "output tokens per chain (k)", "{:.0f}", 0.001),
    ("abnormal_share", "steps not ended normally", "{:.2f}", 1),
]


def num(v: str) -> float | None:
    if v in ("", "None"):
        return None
    if v in ("True", "False"):
        return float(v == "True")
    return float(v)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tables", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    rows = []
    for t in args.tables:
        for r in csv.DictReader(t.open()):
            row = {k: r[k] for k in ("scaffold", "model", "strategy", "chain")}
            row.update({k: num(r[k]) for k, *_ in LAYERS if k in r})
            row["step_share"] = float(r["steps_passed"]) / float(r["steps"])
            row["abnormal_share"] = float(r["abnormal_steps"]) / float(r["steps"])
            row["lost"] = r.get("workspace_lost") == "True"
            rows.append(row)
    chains = sorted({r["chain"] for r in rows})
    cells = sorted({(r["model"], r["scaffold"], r["strategy"]) for r in rows})
    models = sorted({r["model"] for r in rows})

    def per_chain(rs: list[dict], key: str) -> dict[str, float]:
        out = {}
        for c in chains:
            v = [r[key] for r in rs if r["chain"] == c and r[key] is not None]
            if v:
                out[c] = st.mean(v)
        return out

    def cell_name(cell) -> str:
        return " × ".join(cell if len(models) > 1 else cell[1:])

    def table(groups: list[tuple[str, list[dict]]]) -> list[str]:
        out = ["| configuration | chain runs | " + " | ".join(h for _, h, *_ in LAYERS) + " |",
               "|---|---|" + "---|" * len(LAYERS)]
        for name, rs in groups:
            vals = []
            for key, _, fmt, scale in LAYERS:
                pc = per_chain(rs, key)
                vals.append(fmt.format(st.mean(pc.values()) * scale) if pc else "–")
            out.append(f"| {name} | {len(rs)} | " + " | ".join(vals) + " |")
        return out

    def by_chain(key: str, fmt: str) -> list[str]:
        out = ["| configuration | " + " | ".join(chains) + " |", "|---|" + "---|" * len(chains)]
        for cell in cells:
            pc = per_chain([r for r in rows if (r["model"], r["scaffold"], r["strategy"]) == cell], key)
            out.append(f"| {cell_name(cell)} | " + " | ".join(fmt.format(pc[c]) if c in pc else "–" for c in chains) + " |")
        return out

    counts = ", ".join(f"{c} {sum(r['chain'] == c for r in rows)}" for c in chains)
    out = ["# Quality profile per configuration over existing runs", "",
           f"{len(rows)} chain runs ({counts}). Every layer is averaged within a chain first and the chains then count "
           "equally. All shares are between 0 and 1. Description only: no statement was made on these runs for this "
           "table before they were read, and nothing is tested.", "",
           f"{sum(r['lost'] for r in rows)} runs whose workspace download failed after the verifier had run are left out of "
           "behaviours missed and tests (the code existed, only its copy is missing): "
           + (", ".join(f"{r['scaffold']} {r['strategy']} {r['chain']}" for r in rows if r["lost"]) or "none")
           + ". The static columns read the last workspace a run left.", "", "## Every cell", "",
           *table([(cell_name(c), [r for r in rows if (r["model"], r["scaffold"], r["strategy"]) == c]) for c in cells]),
           "", "## By factor", "",
           *table([(s, [r for r in rows if r["scaffold"] == s]) for s in sorted({r["scaffold"] for r in rows})]
                  + [(g, [r for r in rows if r["strategy"] == g]) for g in sorted({r["strategy"] for r in rows})]),
           "", "## By chain", "",
           *table([(c, [r for r in rows if r["chain"] == c]) for c in chains]),
           "", "## Behaviours missed, by cell and chain", "", *by_chain("missed", "{:.2f}"),
           "", "## Mutants their tests detect, by cell and chain", "", *by_chain("tests", "{:.2f}"),
           "", "## Every step passed, by cell and chain", "", *by_chain("all_pass", "{:.2f}")]
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
