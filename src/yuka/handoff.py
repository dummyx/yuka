"""Cross-agent hand-off compiler.

Given a finished Harbor job over *chain* tasks (multi-step tasks whose per-step workspace
snapshots were collected as artifacts), build derived tasks in which a *successor* agent
continues the chain from the state a *predecessor* left behind.

    chain:        step1 ---> step2 ---> step3
    predecessor:  agent A (or the oracle = human reference) runs step1 [and step2]
    derived task: starts at step2 [or step3] with A's workspace, run with agent B

Running the derived dataset with every agent of interest yields the maintainability matrix
Maint(P -> S). The oracle/human row is the control. Derived tasks are ordinary Harbor
multi-step tasks: the first remaining step carries the snapshot in its ``workdir/`` and a
``setup.sh`` that swaps the workspace, so no image rebuild is needed on any backend.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .analysis.loader import is_trial_dir, result_path
from .tasks import copy_task, load_task
from .util import read_json, read_toml, short_hash, slugify, write_json, write_toml

SETUP_SH = """#!/bin/bash
# Yuka hand-off: replace the workspace with the predecessor's snapshot.
set -e
WD="$(cd "$(dirname "$0")" && pwd)"
SNAP="$WD/.yuka_handoff/workspace"
if [ -d "$SNAP" ]; then
  find "$WD" -mindepth 1 -maxdepth 1 ! -name .yuka_handoff ! -name setup.sh -exec rm -rf {} +
  cp -a "$SNAP/." "$WD/"
  rm -rf "$WD/.yuka_handoff"
fi
rm -f "$WD/setup.sh"
"""

HANDOFF_NOTE = (
    "\n\n---\n*Note:* this request continues work on an existing codebase. The previous "
    "request(s) have already been worked on by another developer; their changes are in the "
    "repository as you find it. Review the code before extending it.\n"
)


@dataclass
class Predecessor:
    job_name: str
    trial_name: str
    agent: str
    model: str | None
    strategy: str | None
    label: str
    steps: list[str]
    rewards: dict[str, dict[str, float]] = field(default_factory=dict)

    @property
    def is_human(self) -> bool:
        return self.agent == "oracle"


def _trial_dirs(job_dir: Path) -> list[Path]:
    return sorted(p for p in Path(job_dir).iterdir() if is_trial_dir(p))


def _cell_from_manifest(manifest: dict | None, job_name: str) -> dict[str, Any]:
    if manifest:
        for cell in manifest.get("cells", []):
            if cell.get("job_name") == job_name:
                return cell
    from .matrix import parse_job_name

    return parse_job_name(job_name) or {}


def _step_rewards(results: dict) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for step in results.get("step_results") or []:
        vr = step.get("verifier_result") or {}
        out[step["step_name"]] = dict(vr.get("rewards") or {})
    return out


def compile_handoffs(
    job_dir: Path,
    chains_dir: Path,
    out_dir: Path,
    *,
    manifest: dict | None = None,
    boundaries: list[int] | None = None,
    min_predecessor_reward: float | None = 1.0,
    add_note: bool = True,
    require_all_predecessor_steps_pass: bool = False,
) -> list[dict[str, Any]]:
    """Build derived tasks; returns an index of what was produced (also written as JSON)."""
    job_dir, chains_dir, out_dir = Path(job_dir), Path(chains_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    job_name = job_dir.name
    cell = _cell_from_manifest(manifest, job_name)
    index: list[dict[str, Any]] = []

    for trial_dir in _trial_dirs(job_dir):
        results = read_json(result_path(trial_dir), {})
        # Harbor records [task].name (e.g. "yuka/txnledger"); the chain directory is the last component.
        task_name = (results.get("task_name") or trial_dir.name.split("__")[0]).split("/")[-1]
        chain_dir = chains_dir / task_name
        if not (chain_dir / "task.toml").exists():
            chain_dir = chains_dir / trial_dir.name.split("__")[0]
        if not (chain_dir / "task.toml").exists():
            continue
        chain = load_task(chain_dir)
        if not chain.steps:
            continue
        agent_info = results.get("agent_info") or {}
        config = read_json(trial_dir / "config.json", {})
        agent_cfg = config.get("agent") or {}
        agent_name = agent_info.get("name") or agent_cfg.get("name") or "unknown"
        model_name = (agent_info.get("model_info") or {}).get("name") or agent_cfg.get("model_name")
        pred_label = "human" if agent_name == "oracle" else slugify(
            "-".join(x for x in [cell.get("agent_label") or agent_name,
                                   cell.get("model_label") or (model_name or "").split("/")[-1],
                                   cell.get("strategy") or ""] if x), 60)
        rewards = _step_rewards(results)
        n = len(chain.steps)
        for k in boundaries or range(1, n):
            if not 1 <= k < n:
                continue
            pred_steps, succ_steps = list(chain.steps[:k]), list(chain.steps[k:])
            last = pred_steps[-1]
            snapshot = trial_dir / "steps" / last / "artifacts" / "workspace"
            if not snapshot.is_dir():
                continue
            if min_predecessor_reward is not None:
                checked = pred_steps if require_all_predecessor_steps_pass else [last]
                if any(rewards.get(s, {}).get("reward", 0) < min_predecessor_reward for s in checked):
                    continue
            trial_short = short_hash(trial_dir.name)
            derived_name = f"{task_name}__from-{last}__{pred_label}__{trial_short}"
            dst = out_dir / derived_name
            if dst.exists():
                shutil.rmtree(dst)
            _write_derived_task(chain_dir, dst, succ_steps, snapshot, add_note)
            pred = Predecessor(job_name=job_name, trial_name=trial_dir.name, agent=agent_name,
                               model=model_name, strategy=cell.get("strategy"), label=pred_label,
                               steps=pred_steps, rewards=rewards)
            handoff = {
                "chain": task_name, "boundary": k, "predecessor_steps": pred_steps,
                "successor_steps": succ_steps, "predecessor": pred.__dict__,
                "snapshot_source": str(snapshot),
            }
            cfg = read_toml(dst / "task.toml")
            cfg.setdefault("metadata", {})["yuka_handoff"] = _strip_none(json.loads(json.dumps(handoff)))
            cfg["metadata"]["yuka_kind"] = "derived"
            cfg["task"]["name"] = f"yuka/{derived_name}"
            cfg["task"]["description"] = (
                f"Hand-off: continue '{task_name}' from step '{succ_steps[0]}' on code left by "
                f"{pred_label} (trial {trial_dir.name})."
            )
            write_toml(dst / "task.toml", cfg)
            write_json(dst / "handoff.json", handoff)
            index.append({"task": derived_name, "path": str(dst), **handoff})

    metric_src = chains_dir / "metric.py"
    if metric_src.exists():
        shutil.copy2(metric_src, out_dir / "metric.py")
    existing = read_json(out_dir / "index.json", [])
    known = {e["task"] for e in index}
    merged = [e for e in existing if e.get("task") not in known] + index
    write_json(out_dir / "index.json", merged)
    return index


def _strip_none(value):
    """TOML has no null: drop None values recursively (kept in handoff.json)."""
    if isinstance(value, dict):
        return {k: _strip_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_strip_none(v) for v in value if v is not None]
    return value


def _write_derived_task(chain_dir: Path, dst: Path, succ_steps: list[str], snapshot: Path, add_note: bool) -> None:
    dst.mkdir(parents=True)
    for name in ("environment", "tests", "README.md"):
        src = chain_dir / name
        if src.is_dir():
            copy_task(src, dst / name)
        elif src.is_file():
            shutil.copy2(src, dst / name)
    (dst / "steps").mkdir()
    for step in succ_steps:
        copy_task(chain_dir / "steps" / step, dst / "steps" / step)
    first = dst / "steps" / succ_steps[0]
    workdir = first / "workdir"
    workdir.mkdir(exist_ok=True)
    shutil.copytree(snapshot, workdir / ".yuka_handoff" / "workspace", symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
    (workdir / "setup.sh").write_text(SETUP_SH)
    (workdir / "setup.sh").chmod(0o755)
    if add_note:
        instr = first / "instruction.md"
        instr.write_text(instr.read_text().rstrip() + HANDOFF_NOTE)
    cfg = read_toml(chain_dir / "task.toml")
    cfg["steps"] = [s for s in cfg.get("steps", []) if s["name"] in succ_steps]
    write_toml(dst / "task.toml", cfg)
