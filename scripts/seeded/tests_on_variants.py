"""Run the tests each strategy's first-step code base left against the seeded variants of the reference.

On the structural variants (behaviour identical to the reference) a failing test is a false alarm: the test is
tied to how the reference happens to be written. On the latent variants a failing test is a detection. Only tests
that pass on the clean reference count.

    uv run python scripts/seeded/tests_on_variants.py jobs/prg-strat-budget__* jobs/tsubame-strat-budget__* \
        --out analysis/seeded/tests_on_variants.csv
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sm = _load("seeded_measures", ROOT / "scripts/seeded/seeded_measures.py")
FIRST = {"ratelimit": "bucket", "txnledger": "core"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    bases = sm.code_bases(args.jobs)
    work = []
    for chain, step in FIRST.items():
        variants = sorted(p.name for p in (sm.BUILD / "variants" / chain).iterdir() if p.is_dir())
        work += [(chain, step, b, variants) for b in bases.get((chain, step), [])]

    def one(item) -> list[dict]:
        chain, step, base, variants = item
        ref = sm.tests_left.run_tests(base["tests"], sm.BUILD / "variants" / chain / "clean", chain) or {}
        valid = {t for t, ok in ref.items() if ok}
        out = []
        for v in variants:
            res = sm.tests_left.run_tests(base["tests"], sm.BUILD / "variants" / chain / v, chain) if valid else None
            failing = sorted(t for t in valid if res is not None and not res.get(t, True))
            out.append({"chain": chain, "code_base": base["id"], "strategy": base["strategy"], "scaffold": base["scaffold"], "variant": v,
                        "valid_tests": len(valid), "tests_failing": len(failing), "first_failing": failing[0] if failing else ""})
        return out

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for part in pool.map(one, work) for r in part]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    strategies = sorted({r["strategy"] for r in rows}, key=lambda g: (g != "vanilla", g))
    for chain in FIRST:
        print(f"\n{chain}: code bases with at least one valid test failing on the variant / code bases with valid tests")
        print("| variant | " + " | ".join(strategies) + " |")
        print("|---|" + "---|" * len(strategies))
        for v in sorted({r["variant"] for r in rows if r["chain"] == chain}):
            cells = []
            for g in strategies:
                rs = [r for r in rows if r["chain"] == chain and r["variant"] == v and r["strategy"] == g and int(r["valid_tests"])]
                cells.append(f"{sum(int(r['tests_failing']) > 0 for r in rs)}/{len(rs)}")
            print(f"| {v} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
