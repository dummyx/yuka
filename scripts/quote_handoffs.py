"""Copy a hand-off set compiled before 2026-11-19 and give it the earlier requests, quoted, as `yuka handoff compile`
now writes them: the first successor step ends with the hand-off note and the quote of every earlier request, each
later successor step with the quote of everything before it. Nothing else changes (inherited code, tests, task
names), so the copy and the source differ only in the instructions.

    uv run python scripts/quote_handoffs.py tasks/derived/tsubame-strat-budget-jpatch-seq \
        tasks/derived/tsubame-strat-budget-jpatch-seq-quote
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from yuka.handoff import HANDOFF_NOTE
from yuka.tasks import CHAIN_NOTE, load_task, own_request, quote_requests

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    index = json.loads((dst / "index.json").read_text())
    for entry in index:
        task = dst / entry["task"]
        chain = load_task(ROOT / "tasks/chains" / entry["chain"])
        own = {s: own_request((ROOT / "tasks/chains" / entry["chain"] / "steps" / s / "instruction.md").read_text()) for s in chain.steps}
        for step in entry["successor_steps"]:
            earlier = [own[s] for s in chain.steps[: chain.steps.index(step)]]
            mine = own_request((task / "steps" / step / "instruction.md").read_text())
            assert mine == own[step], f"{task.name}/{step}: the instruction differs from the chain's"
            note = HANDOFF_NOTE if step == entry["successor_steps"][0] else CHAIN_NOTE
            (task / "steps" / step / "instruction.md").write_text(mine + note + quote_requests(earlier))
        entry["path"] = str(task)
        entry["quotes_earlier"] = True
        handoff = json.loads((task / "handoff.json").read_text())
        handoff["quotes_earlier"] = True
        (task / "handoff.json").write_text(json.dumps(handoff, indent=2) + "\n")
    (dst / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    print(f"{len(index)} hand-off tasks -> {dst}")


if __name__ == "__main__":
    main()
