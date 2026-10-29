"""Usage strategies: *how* an agent is used, independent of which agent or model.

A strategy is a YAML file that maps onto Harbor job-config knobs:

* ``extra_instruction_paths`` / ``extra_instructions`` – text appended to every task
  instruction (Harbor appends these after the task's own instruction)
* ``agent_kwargs`` – options passed to every agent (e.g. ``prompt_template_path``)
* ``agent_overrides`` – per-agent kwargs, keyed by Harbor agent name
* ``skills`` – skill directories/sources made available to agents that support skills
* ``env`` – extra agent-phase environment variables
* ``resume_trajectory`` – for multi-step tasks, continue the native session between steps

Strategies are the third axis of the experiment matrix (agent x model x strategy).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .util import read_yaml


class Strategy(BaseModel):
    name: str
    description: str = ""
    extra_instruction_paths: list[str] = Field(default_factory=list)
    extra_instructions: list[str] = Field(default_factory=list)
    agent_kwargs: dict[str, Any] = Field(default_factory=dict)
    agent_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    skills: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    resume_trajectory: bool | None = None
    tags: list[str] = Field(default_factory=list)

    def kwargs_for(self, agent_name: str) -> dict[str, Any]:
        merged = dict(self.agent_kwargs)
        merged.update(self.agent_overrides.get(agent_name, {}))
        return merged


def load_strategy(path: Path) -> Strategy:
    path = Path(path)
    data = read_yaml(path) or {}
    data.setdefault("name", path.stem)
    strategy = Strategy.model_validate(data)
    base = path.parent
    strategy.extra_instruction_paths = [
        str((base / p).resolve()) if not Path(p).is_absolute() else p
        for p in strategy.extra_instruction_paths
    ]
    for key in ("prompt_template_path", "config_file"):
        value = strategy.agent_kwargs.get(key)
        if isinstance(value, str) and not Path(value).is_absolute():
            strategy.agent_kwargs[key] = str((base / value).resolve())
        for overrides in strategy.agent_overrides.values():
            value = overrides.get(key)
            if isinstance(value, str) and not Path(value).is_absolute():
                overrides[key] = str((base / value).resolve())
    strategy.skills = [
        str((base / s).resolve()) if (base / s).exists() else s for s in strategy.skills
    ]
    return strategy


def find_strategy(name: str, strategies_dir: Path) -> Strategy:
    candidate = Path(name)
    if candidate.suffix in {".yaml", ".yml"} and candidate.exists():
        return load_strategy(candidate)
    for ext in (".yaml", ".yml"):
        path = Path(strategies_dir) / f"{name}{ext}"
        if path.exists():
            return load_strategy(path)
    raise FileNotFoundError(f"strategy {name!r} not found in {strategies_dir}")


def list_strategies(strategies_dir: Path) -> list[Strategy]:
    out: list[Strategy] = []
    for path in sorted(Path(strategies_dir).glob("*.y*ml")):
        out.append(load_strategy(path))
    return out
