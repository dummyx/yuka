"""The three statements made before the fresh sample of the prg strategy matrix (configs/experiments/prg-matrix-quote-r3.yaml),
read from a matrix_profile.py table. Written on 2026-11-24 and dry-run on the first sample, before rounds 3 and 4 started.

    uv run python scripts/matrix_followup.py analysis/prg-matrix-quote-2/profile.csv --out analysis/prg-matrix-quote-2/statements.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("profile", type=Path, help="profile.csv of matrix_profile.py")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    spec = importlib.util.spec_from_file_location("matrix_profile", ROOT / "scripts/matrix_profile.py")
    mp = importlib.util.module_from_spec(spec)
    sys.modules["matrix_profile"] = mp
    spec.loader.exec_module(mp)
    rows = []
    for r in csv.DictReader(args.profile.open()):
        rows.append({**r, "tests": float(r["tests"]) if r["tests"] not in ("", "None") else None,
                     "all_pass": float(r["all_pass"] == "True")})
    scaffolds = tuple(sorted({r["scaffold"] for r in rows}))

    def share(rs: list[dict]) -> str:
        return f"{int(sum(r['all_pass'] for r in rs))}/{len(rs)}"
    vanilla = [r for r in rows if r["strategy"] == "vanilla"]
    tests = [
        ("1. tdd's tests detect more mutants than vanilla's", "tdd − vanilla",
         *mp.permutation(rows, "tests", "strategy", ("scaffold", "chain"), ("tdd", "vanilla")), ""),
        ("2. the scaffolds differ in chains with every step passed", f"{scaffolds[0]} − {scaffolds[1]}",
         *mp.permutation(rows, "all_pass", "scaffold", ("strategy", "chain"), scaffolds),
         " against ".join(share([r for r in rows if r["scaffold"] == s]) for s in scaffolds)),
        ("3. under vanilla the scaffolds differ in chains with every step passed", f"{scaffolds[0]} − {scaffolds[1]}",
         *mp.permutation(vanilla, "all_pass", "scaffold", ("chain",), scaffolds),
         " against ".join(share([r for r in vanilla if r["scaffold"] == s]) for s in scaffolds)),
    ]
    order = sorted(range(len(tests)), key=lambda i: tests[i][3])
    holm: dict[int, bool] = {}
    for rank, i in enumerate(order):
        holm[i] = tests[i][3] <= 0.05 / (len(tests) - rank) and all(holm[j] for j in order[:rank])
    out = [f"# Statements made before the fresh sample: {args.profile}", "", f"{len(rows)} chain runs.", "",
           "| statement | statistic | value | counts | p | Holm at 0.05 |", "|---|---|---|---|---|---|"]
    for i, (label, what, value, p, counts) in enumerate(tests):
        out.append(f"| {label} | {what} | {value:+.3f} | {counts} | {p:.4f} | {'holds' if holm[i] else 'not shown'} |")
    args.out.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
