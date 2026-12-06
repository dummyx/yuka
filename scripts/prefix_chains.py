#!/usr/bin/env python3
"""Write copies of the chains cut to their first N steps.

    uv run python scripts/prefix_chains.py tasks/chains build/chains-prefix/2 2
    uv run python scripts/prefix_chains.py tasks/chains build/size2/chains-3 3 ratelimit txnledger   # only these chains

Used by the writer-size x maintainer-size experiment on prg (configs/experiments/prg-size-*.yaml): writers run the
one-step chains (only the first step can become a hand-off after step 1), and `yuka handoff compile --chains
<two-step chains> --boundary 1` then gives hand-off tasks whose successor does exactly one step, the first after
the hand-off. The task name is kept (`yuka/<chain>`), so job directories of the full chains compile against the
cut ones as well. Idempotent: an up-to-date copy is left untouched.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

from yuka.tasks import _same_tree, copy_task
from yuka.util import read_toml, write_toml


def cut(chain: Path, dst: Path, n: int) -> list[str]:
    cfg = read_toml(chain / "task.toml")
    steps = [s["name"] for s in cfg.get("steps", [])][:n]
    copy_task(chain, dst)
    for step_dir in (dst / "steps").iterdir():
        if step_dir.name not in steps:
            shutil.rmtree(step_dir)
    for suite_dir in (dst / "tests" / "suites").iterdir():
        if suite_dir.is_dir() and suite_dir.name not in steps:
            shutil.rmtree(suite_dir)
    cfg["steps"] = [s for s in cfg["steps"] if s["name"] in steps]
    cfg.setdefault("metadata", {})["yuka_steps"] = steps
    write_toml(dst / "task.toml", cfg)
    suites = json.loads((dst / "tests" / "suites.json").read_text())
    suites["order"] = [s for s in suites["order"] if s in steps]
    (dst / "tests" / "suites.json").write_text(json.dumps(suites) + "\n")
    return steps


def main() -> int:
    src, out, n, only = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), set(sys.argv[4:])
    out.mkdir(parents=True, exist_ok=True)
    unknown = only - {p.name for p in src.iterdir()}
    if unknown:
        print(f"no such chain in {src}: {sorted(unknown)}", file=sys.stderr)
        return 1
    for chain in sorted(p for p in src.iterdir() if (p / "task.toml").exists() and (not only or p.name in only)):
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            staged = Path(tmp) / chain.name
            steps = cut(chain, staged, n)
            final = out / chain.name
            if final.exists() and _same_tree(staged, final):
                print(f"{chain.name}: {steps} (unchanged)")
                continue
            if final.exists():
                shutil.rmtree(final)
            shutil.move(str(staged), str(final))
            print(f"{chain.name}: {steps}")
    if (src / "metric.py").exists():
        shutil.copy2(src / "metric.py", out / "metric.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
