"""Load Harbor job/trial directories into a uniform record model."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..matrix import parse_job_name
from ..util import read_json, read_toml


@dataclass
class StepRecord:
    name: str
    index: int
    rewards: dict[str, float] = field(default_factory=dict)
    agent_dir: Path | None = None
    verifier_dir: Path | None = None
    workspace: Path | None = None
    workspace_source: str | None = None  # artifact:workspace | artifact:app | None
    outcome_source: str | None = None  # rewards | reward.json | ctrf | None (where the pass fractions came from)
    exception: str | None = None
    agent_seconds: float | None = None
    verifier_seconds: float | None = None
    input_tokens: int | None = None
    cache_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None

    @property
    def reward(self) -> float | None:
        return self.rewards.get("reward")

    @property
    def tests_total(self) -> int | None:
        value = self.rewards.get("tests_total")
        return int(value) if value is not None else None

    @property
    def tests_passed(self) -> int | None:
        value = self.rewards.get("tests_passed")
        return int(value) if value is not None else None

    @property
    def trajectory_path(self) -> Path | None:
        if self.agent_dir and (self.agent_dir / "trajectory.json").exists():
            return self.agent_dir / "trajectory.json"
        return None

    def trajectory(self) -> dict[str, Any] | None:
        path = self.trajectory_path
        return read_json(path) if path else None

    def agent_exit(self) -> str | None:
        """How the agent itself ended the step, when its native trajectory says so. mini-swe-agent writes
        ``info.exit_status`` (``Submitted``, ``RepeatedFormatError``, ``LimitsExceeded``, ``TimeExceeded``, ...);
        the ATIF conversion keeps only the messages, so a step the agent gave up on looks like a short normal one
        there. Yuka's Terminus-2 wrapper writes ``terminus2.exit.json`` (``LengthRetriesExceeded`` when it gave up
        after replies cut at max_tokens, ``AgentTimeout`` when the step was cancelled, else null). Other agents: None."""
        if not self.agent_dir:
            return None
        native = self.agent_dir / "mini-swe-agent.trajectory.json"
        if native.exists():
            try:
                status = (read_json(native).get("info") or {}).get("exit_status")
            except (OSError, ValueError, AttributeError):
                return None
            return str(status) if status else None
        t2 = self._terminus2_exit()
        status = t2.get("exit_status") if t2 else None
        return str(status) if status else None

    def _terminus2_exit(self) -> dict[str, Any] | None:
        if not self.agent_dir or not (self.agent_dir / "terminus2.exit.json").exists():
            return None
        try:
            data = read_json(self.agent_dir / "terminus2.exit.json")
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def length_retries(self) -> int | None:
        """Hidden model re-queries after replies cut at max_tokens in this step (Terminus-2 wrapper); None if unknown."""
        t2 = self._terminus2_exit()
        value = t2.get("length_retries") if t2 else None
        return int(value) if value is not None else None

    def failed_tests(self) -> list[str]:
        """Names of failing/erroring hidden tests, parsed from JUnit XML (Yuka verifiers) or
        ``ctrf.json`` (Harbor Hub / Terminal-Bench verifiers) in the verifier dir."""
        if not self.verifier_dir or not self.verifier_dir.is_dir():
            return []
        out: set[str] = set()
        for xml in sorted(self.verifier_dir.glob("*.xml")):
            out.update(parse_junit_failures(xml))
        if not out:
            out.update(parse_ctrf_failures(self.verifier_dir / "ctrf.json"))
        return sorted(out)


@dataclass
class TrialRecord:
    trial_dir: Path
    job_name: str
    trial_name: str
    task_name: str
    task_path: Path | None
    kind: str  # chain | derived | task
    chain: str
    agent: str
    model: str | None
    agent_label: str
    model_label: str
    strategy: str | None
    experiment: str | None
    steps: list[StepRecord]
    reward: float | None
    rewards: dict[str, float]
    exception: str | None
    started_at: datetime | None
    finished_at: datetime | None
    handoff: dict[str, Any] | None
    metadata: dict[str, Any]
    attempt: int = 0

    @property
    def is_human(self) -> bool:
        return self.agent == "oracle"

    @property
    def predecessor_label(self) -> str | None:
        if self.handoff:
            return self.handoff.get("predecessor", {}).get("label")
        return None

    @property
    def successor_label(self) -> str:
        return "human" if self.is_human else "-".join(x for x in [self.agent_label, self.model_label, self.strategy or ""] if x and x != "none")


def parse_junit_failures(path: Path) -> list[str]:
    """Return ``<module>::<test>`` ids of failed or errored test cases in a JUnit XML file."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return []
    out: list[str] = []
    for case in root.iter("testcase"):
        if not any(child.tag in ("failure", "error") for child in case):
            continue
        name = " ".join((case.get("name") or "").split())
        module = (case.get("classname") or "").split(".")[-1]
        out.append(f"{module}::{name}" if module else name)
    return out


def read_ctrf(path: Path) -> dict[str, Any] | None:
    """Return the ``results`` object of a CTRF (Common Test Report Format) JSON file, or None."""
    data = read_json(path)
    if not isinstance(data, dict):
        return None
    results = data.get("results", data)
    return results if isinstance(results, dict) and isinstance(results.get("summary"), dict) else None


def ctrf_rewards(path: Path) -> dict[str, float | int]:
    """Derive Yuka-style pass fractions from a CTRF summary (``summary.tests`` / ``summary.passed``).

    ``regression_pass_frac`` is deliberately absent: single-step verifiers have no regression suite.
    """
    results = read_ctrf(path)
    if not results:
        return {}
    summary = results["summary"]
    try:
        tests = int(summary.get("tests") or 0)
        passed = int(summary.get("passed") or 0)
    except (TypeError, ValueError):
        return {}
    return {"tests_total": tests, "tests_passed": passed,
            "step_pass_frac": (passed / tests) if tests else 0.0,
            "step_pass": int(passed == tests and tests > 0)}


def _ctrf_test_id(name: str) -> str:
    """``tests/test_x.py::test_a[1]`` -> ``test_x::test_a[1]`` so ids line up with the JUnit form."""
    name = " ".join(name.split())
    if "::" in name:
        module, _, rest = name.partition("::")
        module = module.replace("\\", "/").split("/")[-1]
        if module.endswith(".py"):
            module = module[:-3]
        return f"{module}::{rest}" if module else rest
    return name


def parse_ctrf_failures(path: Path) -> list[str]:
    """Return ids of test cases with status ``failed`` in a CTRF JSON file."""
    results = read_ctrf(path)
    if not results:
        return []
    out: list[str] = []
    for case in results.get("tests") or []:
        if isinstance(case, dict) and case.get("status") == "failed" and case.get("name"):
            out.append(_ctrf_test_id(str(case["name"])))
    return out


def resolve_outcome(rewards: dict[str, Any], verifier_dir: Path | None) -> tuple[dict[str, float | int], str | None]:
    """Fill in pass fractions for a step and say where they came from.

    Yuka's verifiers put ``step_pass_frac`` etc. straight into Harbor's rewards; Hub tasks (e.g.
    Terminal-Bench) only write ``reward.txt`` plus a CTRF report, so derive the fractions from
    ``verifier/ctrf.json`` when the rewards lack them.
    """
    rewards = dict(rewards)
    if "step_pass_frac" in rewards:
        return rewards, "rewards"
    if not verifier_dir:
        return rewards, None
    reward_json = read_json(verifier_dir / "reward.json")
    if isinstance(reward_json, dict) and "step_pass_frac" in reward_json:
        for k, v in reward_json.items():
            rewards.setdefault(k, v)
        return rewards, "reward.json"
    derived = ctrf_rewards(verifier_dir / "ctrf.json")
    if derived:
        for k, v in derived.items():
            rewards.setdefault(k, v)
        return rewards, "ctrf"
    return rewards, None


def resolve_workspace(artifacts_dir: Path) -> tuple[Path | None, str | None]:
    """Prefer Yuka's declared ``workspace`` artifact; fall back to Harbor's ``app`` collection of the agent's working dir."""
    for name in ("workspace", "app"):
        candidate = Path(artifacts_dir) / name
        if candidate.is_dir():
            return candidate, f"artifact:{name}"
    return None, None


def result_path(trial_dir: Path) -> Path:
    """Harbor writes ``result.json`` per trial (older docs say ``results.json``)."""
    for name in ("result.json", "results.json"):
        if (Path(trial_dir) / name).exists():
            return Path(trial_dir) / name
    return Path(trial_dir) / "result.json"


def is_trial_dir(path: Path) -> bool:
    """Trial dirs hold ``trial.log``; job dirs also have config/result JSON but ``job.log``."""
    path = Path(path)
    return path.is_dir() and (path / "trial.log").exists() and result_path(path).exists()


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _seconds(timing: dict | None) -> float | None:
    if not timing:
        return None
    a, b = _dt(timing.get("started_at")), _dt(timing.get("finished_at"))
    return (b - a).total_seconds() if a and b else None


def _agent_ctx(ctx: dict | None) -> dict[str, Any]:
    ctx = ctx or {}
    return {"input_tokens": ctx.get("n_input_tokens"), "cache_tokens": ctx.get("n_cache_tokens"),
            "output_tokens": ctx.get("n_output_tokens"), "cost_usd": ctx.get("cost_usd")}


def _exc(info: dict | None) -> str | None:
    if not info:
        return None
    return f"{info.get('exception_type')}: {str(info.get('exception_message'))[:300]}"


def resolve_task_dir(config: dict, results: dict, task_roots: list[Path]) -> Path | None:
    task_cfg = config.get("task") or {}
    candidates: list[Path] = []
    for key in ("path",):
        value = task_cfg.get(key)
        if value:
            candidates.append(Path(value))
    task_id = results.get("task_id") or {}
    if isinstance(task_id, dict) and task_id.get("path"):
        candidates.append(Path(task_id["path"]))
    task_name = (results.get("task_name") or "").split("/")[-1] or None
    for root in task_roots:
        if task_name:
            candidates.append(Path(root) / task_name)
        for sub in Path(root).glob("*/") if Path(root).is_dir() else []:
            if task_name and (sub / task_name / "task.toml").exists():
                candidates.append(sub / task_name)
    for c in candidates:
        if (c / "task.toml").exists():
            return c
    return None


def load_trial(trial_dir: Path, *, manifest_cells: dict[str, dict] | None = None,
               task_roots: list[Path] | None = None) -> TrialRecord | None:
    trial_dir = Path(trial_dir)
    results = read_json(result_path(trial_dir))
    if not results:
        return None
    config = read_json(trial_dir / "config.json", {}) or {}
    job_name = trial_dir.parent.name
    cell = (manifest_cells or {}).get(job_name) or parse_job_name(job_name) or {}
    agent_info = results.get("agent_info") or {}
    agent_cfg = config.get("agent") or {}
    agent = agent_info.get("name") or agent_cfg.get("name") or "unknown"
    model = (agent_info.get("model_info") or {}).get("name") or agent_cfg.get("model_name")
    task_dir = resolve_task_dir(config, results, task_roots or [])
    metadata: dict[str, Any] = {}
    if task_dir:
        cfg = read_toml(task_dir / "task.toml")
        metadata = cfg.get("metadata", {}) or {}
    handoff = metadata.get("yuka_handoff") or read_json(task_dir / "handoff.json") if task_dir else None
    kind = metadata.get("yuka_kind") or ("derived" if handoff else ("chain" if results.get("step_results") else "task"))
    task_slug = (results.get("task_name") or trial_dir.name.split("__")[0]).split("/")[-1]
    chain = (handoff or {}).get("chain") or metadata.get("yuka_chain") or task_slug
    if kind == "derived" and not handoff:
        chain = chain.split("__from-")[0]

    steps: list[StepRecord] = []
    step_results = results.get("step_results") or []
    if step_results:
        for i, sr in enumerate(step_results):
            name = sr["step_name"]
            sdir = trial_dir / "steps" / name
            verifier_dir = sdir / "verifier" if (sdir / "verifier").exists() else None
            step_rewards, outcome_source = resolve_outcome((sr.get("verifier_result") or {}).get("rewards") or {}, verifier_dir)
            if "reward" not in step_rewards and (sr.get("exception_info") or {}).get("exception_type") == "VerifierTimeoutError":
                # The hidden tests did not finish on the agent's code within the verifier's limit (a search that
                # never ends, a quadratic loop): Harbor records no reward and drops the rest of the trial. That is a
                # failed step, not a missing one; the pass fractions stay unknown.
                step_rewards = {**step_rewards, "reward": 0.0, "step_pass": 0.0}
                outcome_source = "verifier-timeout"
            ws, ws_source = resolve_workspace(sdir / "artifacts")
            steps.append(StepRecord(
                name=name, index=i, rewards=step_rewards,
                agent_dir=sdir / "agent" if (sdir / "agent").exists() else None,
                verifier_dir=verifier_dir, workspace=ws, workspace_source=ws_source, outcome_source=outcome_source,
                exception=_exc(sr.get("exception_info")),
                agent_seconds=_seconds(sr.get("agent_execution")), verifier_seconds=_seconds(sr.get("verifier")),
                **_agent_ctx(sr.get("agent_result")),
            ))
    else:
        verifier_dir = trial_dir / "verifier" if (trial_dir / "verifier").exists() else None
        step_rewards, outcome_source = resolve_outcome((results.get("verifier_result") or {}).get("rewards") or {}, verifier_dir)
        ws, ws_source = resolve_workspace(trial_dir / "artifacts")
        steps.append(StepRecord(
            name="main", index=0, rewards=step_rewards,
            agent_dir=trial_dir / "agent" if (trial_dir / "agent").exists() else None,
            verifier_dir=verifier_dir, workspace=ws, workspace_source=ws_source, outcome_source=outcome_source, exception=None,
            agent_seconds=_seconds(results.get("agent_execution")), verifier_seconds=_seconds(results.get("verifier")),
            **_agent_ctx(results.get("agent_result")),
        ))
    rewards = dict((results.get("verifier_result") or {}).get("rewards") or {})
    if "reward" not in rewards and any(st.outcome_source == "verifier-timeout" for st in steps):
        # the trial was cut short by a verifier timeout: its reward is the mean over the steps the task has, the
        # timed-out step and the steps that never ran counting 0 (the chains' multi_step_reward_strategy is "mean")
        n_expected = len(read_toml(task_dir / "task.toml").get("steps") or []) if task_dir else 0
        rewards["reward"] = sum(st.reward or 0.0 for st in steps) / max(n_expected, len(steps))
    attempt = 0
    name_parts = trial_dir.name.split("__")
    if len(name_parts) >= 3 and name_parts[-1].isdigit():
        attempt = int(name_parts[-1])
    return TrialRecord(
        trial_dir=trial_dir, job_name=job_name, trial_name=trial_dir.name,
        task_name=task_slug, task_path=task_dir, kind=kind, chain=chain,
        agent=agent, model=model, agent_label=cell.get("agent_label") or agent,
        model_label=cell.get("model_label") or ((model or "none").split("/")[-1]),
        strategy=cell.get("strategy"), experiment=cell.get("experiment"), steps=steps,
        reward=rewards.get("reward"), rewards=rewards, exception=_exc(results.get("exception_info")),
        started_at=_dt(results.get("started_at")), finished_at=_dt(results.get("finished_at")),
        handoff=handoff, metadata=metadata, attempt=attempt,
    )


def iter_job_dirs(paths: list[Path]) -> list[Path]:
    """Accept job dirs, a jobs root, or trial dirs; return job dirs."""
    jobs: list[Path] = []
    for p in paths:
        p = Path(p)
        if is_trial_dir(p):
            jobs.append(p.parent)
        elif any(is_trial_dir(c) for c in p.iterdir() if c.is_dir()):
            jobs.append(p)
        else:
            for c in sorted(p.iterdir()):
                if c.is_dir() and any(is_trial_dir(t) for t in c.iterdir() if t.is_dir()):
                    jobs.append(c)
    seen: set[Path] = set()
    out: list[Path] = []
    for j in jobs:
        if j.resolve() not in seen:
            seen.add(j.resolve())
            out.append(j)
    return out


def load_jobs(paths: list[Path], *, manifest: dict | None = None, task_roots: list[Path] | None = None) -> list[TrialRecord]:
    cells = {c["job_name"]: c for c in (manifest or {}).get("cells", [])}
    trials: list[TrialRecord] = []
    for job_dir in iter_job_dirs(paths):
        for trial_dir in sorted(job_dir.iterdir()):
            if is_trial_dir(trial_dir):
                rec = load_trial(trial_dir, manifest_cells=cells, task_roots=task_roots)
                if rec:
                    trials.append(rec)
    return trials
