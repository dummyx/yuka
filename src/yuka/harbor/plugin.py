"""Harbor job plugin: analyse each trial as soon as it finishes.

    harbor run -c cfg.yaml --plugin yuka.harbor.plugin:YukaPlugin --pk out_dir=analysis/live

Writes ``<trial>/yuka_analysis.json`` with trajectory / code / hygiene metrics so partial
results are available while a long job (or a 24 h HPC allocation) is still running.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from harbor.models.job.plugin import BaseJobPlugin


class YukaPlugin(BaseJobPlugin):
    def __init__(self, out_dir: str | None = None, run_tools: bool = False, task_roots: str = "") -> None:
        self.out_dir = Path(out_dir) if out_dir else None
        self.run_tools = bool(run_tools)
        self.task_roots = [Path(p) for p in task_roots.split(",") if p]

    async def on_job_start(self, job: Any) -> None:
        job.on_trial_ended(self._on_trial_ended)

    async def _on_trial_ended(self, event: Any) -> None:
        from ..analysis.loader import load_trial
        from ..analysis.run import analyse_step
        from ..util import write_json

        trial_dir = Path(getattr(event, "trial_dir", None) or getattr(event, "trial_paths", None).trial_dir)
        trial = load_trial(trial_dir, task_roots=self.task_roots)
        if trial is None:
            return
        rows = [analyse_step(trial, s, self.task_roots, run_tools=self.run_tools, cache_dir=None) for s in trial.steps]
        for r in rows:
            r.pop("_hygiene", None)
        write_json(trial_dir / "yuka_analysis.json", rows)
        if self.out_dir:
            write_json(self.out_dir / trial.job_name / f"{trial.trial_name}.json", rows)

    async def on_job_end(self, job_result: Any) -> None:
        return None
