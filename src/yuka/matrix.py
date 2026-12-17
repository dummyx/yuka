"""Experiment matrix: (agent x model x strategy) -> one Harbor job config per cell.

One job per cell keeps sharding, resuming (``harbor job resume``) and bookkeeping simple:
the job name encodes the cell and ``manifest.json`` records the mapping for the analysis.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .serving import expand as expand_env
from .strategies import Strategy, find_strategy
from .util import deep_merge, read_yaml, slugify, write_json, write_yaml

MODELLESS_AGENTS = {"oracle", "nop", "slow-exec", "zombie-rehearsal", "terminus2-zombie-rehearsal"}   # the last three: yuka.harbor.agents rehearsal agents


class ModelSpec(BaseModel):
    """A model as seen by Harbor agents.

    ``name`` is the Harbor/LiteLLM model string, e.g. ``openai/Qwen/Qwen3.8-27B-FP8`` for an
    OpenAI-compatible vLLM/SGLang server. ``base_url`` and ``api_key_env`` are forwarded to
    the agent's model-connection override. ``model_info`` feeds LiteLLM's registry for
    agents that need context-window metadata for self-hosted models (terminus-2,
    mini-swe-agent).
    """

    name: str
    label: str | None = None
    base_url: str | None = None
    api_key_env: str | None = None
    api_format: str | None = None
    model_info: dict[str, Any] | None = None
    kwargs: dict[str, Any] = Field(default_factory=dict)
    env: dict[str, str] = Field(default_factory=dict)

    @property
    def slug(self) -> str:
        return slugify(self.label or self.name.split("/")[-1])


class AgentSpec(BaseModel):
    name: str
    label: str | None = None
    import_path: str | None = None
    kwargs: dict[str, Any] = Field(default_factory=dict)
    env: dict[str, str] = Field(default_factory=dict)

    @property
    def slug(self) -> str:
        return slugify(self.label or self.name)

    @property
    def modelless(self) -> bool:
        return self.name in MODELLESS_AGENTS


class DatasetSpec(BaseModel):
    path: str | None = None
    name: str | None = None
    version: str | None = None
    task_names: list[str] | None = None
    exclude_task_names: list[str] | None = None
    n_tasks: int | None = None


class EnvironmentSpec(BaseModel):
    type: str = "docker"
    kwargs: dict[str, Any] = Field(default_factory=dict)
    force_build: bool = False
    delete: bool = True
    extra: dict[str, Any] = Field(default_factory=dict)


class ExperimentSpec(BaseModel):
    name: str
    description: str = ""
    jobs_dir: str = "jobs"
    n_attempts: int = 1
    n_concurrent_trials: int = 4
    timeout_multiplier: float = 1.0
    agent_timeout_multiplier: float | None = None   # Harbor: agent phase only (verifier/build keep timeout_multiplier)
    max_retries: int = 0
    quiet: bool = True
    environment: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    datasets: list[DatasetSpec] = Field(default_factory=list)
    models: list[ModelSpec] = Field(default_factory=list)
    agents: list[AgentSpec] = Field(default_factory=list)
    strategies: list[str] = Field(default_factory=lambda: ["vanilla"])
    strategies_dir: str | None = None
    artifacts: list[Any] = Field(default_factory=list)
    verifier_env: dict[str, str] = Field(default_factory=dict)
    extra: dict[str, Any] = Field(default_factory=dict, description="Merged verbatim into every job config.")
    source_path: Path | None = Field(default=None, exclude=True)


class JobCell(BaseModel):
    job_name: str
    agent: str
    agent_label: str
    model: str | None
    model_label: str
    strategy: str
    config_path: str | None = None
    config: dict[str, Any]


def _agent_config(agent: AgentSpec, model: ModelSpec | None, strategy: Strategy) -> dict[str, Any]:
    cfg: dict[str, Any] = {}
    if agent.import_path:
        cfg["import_path"] = agent.import_path
    else:
        cfg["name"] = agent.name
    kwargs: dict[str, Any] = {}
    env: dict[str, str] = {}
    if model is not None:
        cfg["model_name"] = model.name
        if model.base_url:
            cfg["base_url"] = model.base_url
        if model.api_key_env:
            cfg["model_api_key_name"] = model.api_key_env
        if model.api_format:
            cfg["model_api_format"] = model.api_format
        if model.model_info:
            # Self-hosted models are unknown to LiteLLM; agents take the metadata differently.
            if agent.name in {"terminus-2", "terminus", "terminus-1"}:
                kwargs["model_info"] = model.model_info
            elif agent.name == "mini-swe-agent":
                provider = model.name.split("/")[0] if "/" in model.name else "openai"
                kwargs["litellm_model_registry"] = {
                    model.name: {**model.model_info, "litellm_provider": provider, "mode": "chat"},
                }
        kwargs.update(model.kwargs)
        env.update(model.env)
    kwargs.update(agent.kwargs)
    kwargs.update(strategy.kwargs_for(agent.name))
    env.update(agent.env)
    env.update(strategy.env)
    if kwargs:
        cfg["kwargs"] = kwargs
    if env:
        cfg["env"] = env
    if strategy.skills:
        cfg["skills"] = list(strategy.skills)
    if strategy.resume_trajectory is not None:
        cfg["resume_trajectory"] = strategy.resume_trajectory
    return cfg


def expand(spec: ExperimentSpec, repo_root: Path) -> list[JobCell]:
    strategies_dir = Path(spec.strategies_dir) if spec.strategies_dir else repo_root / "configs" / "strategies"
    if not strategies_dir.is_absolute():
        strategies_dir = repo_root / strategies_dir
    strategies = [find_strategy(name, strategies_dir) for name in spec.strategies]
    cells: list[JobCell] = []
    for agent, strategy in itertools.product(spec.agents, strategies):
        models: list[ModelSpec | None] = [None] if agent.modelless else list(spec.models)
        if not models:
            raise ValueError(f"agent {agent.name!r} needs a model but the experiment lists none")
        for model in models:
            model_slug = model.slug if model else "none"
            job_name = f"{slugify(spec.name)}__{agent.slug}__{model_slug}__{slugify(strategy.name)}"
            env_cfg: dict[str, Any] = {
                "type": spec.environment.type,
                "force_build": spec.environment.force_build,
                "delete": spec.environment.delete,
                "kwargs": spec.environment.kwargs,
                **spec.environment.extra,
            }
            if spec.environment.type == "singularity" and "import_path" not in env_cfg:
                env_cfg["import_path"] = "yuka.harbor.envs:SingularityPrebaked"
            config: dict[str, Any] = {
                "job_name": job_name,
                "jobs_dir": spec.jobs_dir,
                "n_attempts": spec.n_attempts,
                "n_concurrent_trials": spec.n_concurrent_trials,
                "timeout_multiplier": spec.timeout_multiplier,
                **({"agent_timeout_multiplier": spec.agent_timeout_multiplier} if spec.agent_timeout_multiplier is not None else {}),
                "quiet": spec.quiet,
                "retry": {"max_retries": spec.max_retries},
                "environment": env_cfg,
                "agents": [_agent_config(agent, model, strategy)],
                "datasets": [d.model_dump(exclude_none=True) for d in spec.datasets],
            }
            if spec.verifier_env:
                config["verifier"] = {"env": spec.verifier_env}
            if spec.artifacts:
                config["artifacts"] = spec.artifacts
            if strategy.extra_instruction_paths:
                config["extra_instruction_paths"] = strategy.extra_instruction_paths
            if strategy.extra_instructions:
                config["extra_instructions"] = strategy.extra_instructions
            if spec.extra:
                config = deep_merge(config, spec.extra)
            cells.append(JobCell(
                job_name=job_name, agent=agent.name, agent_label=agent.slug,
                model=model.name if model else None, model_label=model_slug,
                strategy=strategy.name, config=config,
            ))
    return cells


def load_experiment(path: Path) -> ExperimentSpec:
    """Load an experiment; ``${VAR}``/``${VAR:-default}`` in model fields come from the
    environment, so ``eval "$(yuka serve env -p <profile>)"`` wires a Yuka-served endpoint in."""
    data = expand_env(read_yaml(path) or {})  # ${VAR:-default} anywhere: paths, jobs_dir, env kwargs
    data.setdefault("name", Path(path).stem)
    for model in data.get("models") or []:
        for key in ("name", "base_url", "label"):
            if isinstance(model.get(key), str):
                model[key] = expand_env(model[key])
    spec = ExperimentSpec.model_validate(data)
    spec.source_path = Path(path).resolve()
    return spec


def preflight_cells(cells: list[JobCell]) -> None:
    """Run Harbor's agent preflight (option-schema validation) on every cell's agents, without credentials.

    ``harbor run`` does the same before queueing trials, but by then a cluster job has already paid for
    its node and model start-up: TSUBAME job 9323815 (2026-11-09) died on ``Unknown option
    'max_length_retries'`` seven minutes in. Raises ``ValueError`` naming the cell.
    """
    from harbor.agents.factory import AgentFactory, agent_config_kwargs
    from harbor.models.trial.config import AgentConfig

    for cell in cells:
        for agent in cell.config.get("agents", []):
            cfg = AgentConfig.model_validate(agent)
            kwargs = agent_config_kwargs(cfg)
            for name in ("model_api_key_name", "model_api_format"):
                kwargs.pop(name, None)
            try:
                AgentFactory.get_agent_class_from_config(cfg).preflight(
                    kwargs=kwargs, env=dict(cfg.env or {})
                )
            except ValueError as exc:
                raise ValueError(f"cell {cell.job_name}: {exc}") from exc


def write_configs(cells: list[JobCell], out_dir: Path, spec: ExperimentSpec) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"experiment": spec.name, "description": spec.description, "jobs_dir": spec.jobs_dir,
                "experiment_path": str(spec.source_path) if spec.source_path else "", "cells": []}
    for cell in cells:
        path = out_dir / f"{cell.job_name}.yaml"
        write_yaml(path, cell.config)
        cell.config_path = str(path)
        manifest["cells"].append({
            "job_name": cell.job_name, "agent": cell.agent, "agent_label": cell.agent_label,
            "model": cell.model, "model_label": cell.model_label, "strategy": cell.strategy,
            "config_path": str(path),
        })
    manifest_path = out_dir / "manifest.json"
    write_json(manifest_path, manifest)
    return manifest_path


def parse_job_name(job_name: str) -> dict[str, str] | None:
    """Recover (experiment, agent, model, strategy) from a job name produced by ``expand``."""
    parts = job_name.split("__")
    if len(parts) != 4:
        return None
    experiment, agent, model, strategy = parts
    return {"experiment": experiment, "agent_label": agent, "model_label": model, "strategy": strategy}
