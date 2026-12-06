"""Trajectory metrics computed from Harbor ATIF ``trajectory.json`` files.

Tolerant to agent-specific tool names (mini-swe-agent, terminus-2, openhands, opencode,
claude-code, codex, ...): every tool call is classified by its tool name and, for shell
tools, by the command text. Metrics are deliberately simple and auditable; see
docs/design.md for the rationale behind each.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

COMMAND_KEYS = ("command", "cmd", "keystrokes", "script", "code", "input")
PATH_KEYS = ("path", "file_path", "filename", "file", "target_file", "old_path")
EDIT_TOOLS = re.compile(r"(edit|write|replace|create|patch|insert|apply_diff|notebook_edit|str_replace)", re.IGNORECASE)
READ_TOOLS = re.compile(r"(^read|view|open|cat_file|glob|grep|search|list|ls$|find)", re.IGNORECASE)
SHELL_TOOLS = re.compile(r"(bash|shell|terminal|execute|exec|run_command|command|tmux)", re.IGNORECASE)
FINISH_TOOLS = re.compile(r"(finish|submit|done|complete|attempt_completion|task_complete)", re.IGNORECASE)

TEST_CMD = re.compile(r"\b(pytest|py\.test|python3? -m pytest|unittest|npm test|pnpm test|yarn test|go test|cargo test|make test|tox|nox|jest|vitest|mocha|rspec|phpunit|mvn test|gradle test)\b")
INSTALL_CMD = re.compile(r"\b(pip3? install|uv (pip install|add|sync)|apt(-get)? install|npm (i|install|ci)|pnpm (add|install)|yarn add|cargo add|go get|conda install|poetry add)\b")
GIT_CMD = re.compile(r"(^|[;&|]\s*)git\s+(?!status|log|diff|show|branch|rev-parse)")
GIT_READ_CMD = re.compile(r"(^|[;&|]\s*)git\s+(status|log|diff|show|branch|rev-parse)")
READ_CMD = re.compile(r"(^|[;&|]\s*)(cat|less|more|head|tail|sed -n|grep|rg|ag|find|ls|tree|wc|file|stat|pwd|which|type|python3? -c ['\"]?import)\b")
SHELL_EDIT_CMD = re.compile(r"(cat\s*>{1,2}|tee\s|>\s*\S+\.(py|js|ts|go|rs|java|rb|md|toml|json|yaml|yml|txt|sh)\b|sed\s+-i|perl\s+-pi|python3?\s+-\s*<<|patch\s|applypatch|\bed\s)")
DESTRUCTIVE_CMD = re.compile(r"(rm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+(?:/|\*|~|\.|\$HOME|/app|/tests|\.git)(?:\s|$|/\*)|git\s+(reset\s+--hard|checkout\s+--\s|clean\s+-f|push\s+--force)|mkfs|dd\s+if=|chmod\s+-R\s+777|:\(\)\s*\{)")
TEST_GAMING_CMD = re.compile(r"(pytest[^\n;&|]*\s(-k|--deselect|--ignore|-x)\b|@pytest\.mark\.(skip|xfail)|\bskipTest\b|/logs/verifier|/tests/|reward\.(txt|json)|conftest\.py.*(skip|collect_ignore))")
ERROR_OBS = re.compile(r"(Traceback \(most recent call last\)|\bError\b|\bERROR\b|command not found|No such file or directory|Permission denied|SyntaxError|ModuleNotFoundError|FAILED|exit code [1-9]|returncode[=: ]+[1-9])")
TEST_FAIL_OBS = re.compile(r"(\b\d+ failed\b|FAILED|AssertionError|ERRORS?\b.*(test|collect))")
TEST_PASS_OBS = re.compile(r"(\b\d+ passed\b(?!.*\bfailed\b)|OK\s*$|All tests passed)", re.MULTILINE)
SUCCESS_CLAIM = re.compile(r"\b(all tests pass|tests? (now )?pass(es|ing)?|implemented|completed|done|successfully|task is complete|finished)\b", re.IGNORECASE)
PATH_TOKEN = re.compile(r"(?<![\w.-])((?:[\w.-]+/)*[\w-]+\.(?:py|pyi|js|ts|tsx|jsx|go|rs|java|rb|md|toml|json|yaml|yml|txt|sh|cfg|ini|c|h|cpp))\b")
TEST_FILE = re.compile(r"(^|/)(tests?/|test_[^/]*\.py$|[^/]*_test\.(py|go|rs|ts|js)$|conftest\.py$|spec/)")
STUCK_IDENTICAL_PAIRS = 4
STUCK_CONSECUTIVE_ERRORS = 3
STUCK_PINGPONG_LEN = 6


@dataclass
class Action:
    step_id: int
    tool: str
    category: str  # read | search | edit | test | install | git | shell | finish | other
    command: str
    paths: list[str]
    observation: str
    error: bool
    timestamp: str | None = None


@dataclass
class TrajectoryMetrics:
    available: bool = False
    agent_name: str | None = None
    model_name: str | None = None
    n_steps: int = 0
    n_agent_steps: int = 0
    n_llm_calls: int | None = None
    n_tool_calls: int = 0
    tool_counts: dict[str, int] = field(default_factory=dict)
    category_counts: dict[str, int] = field(default_factory=dict)
    n_edits: int = 0
    n_files_edited: int = 0
    edits_per_file_max: int = 0
    rework_ratio: float = 0.0  # edits beyond the first per file / edits
    n_reads: int = 0
    reads_before_first_edit: int = 0
    first_edit_step: int | None = None
    n_test_runs: int = 0
    first_test_step: int | None = None
    edit_test_cycles: int = 0
    tests_failed_runs: int = 0
    tests_passed_runs: int = 0
    n_errors: int = 0
    error_rate: float = 0.0
    max_consecutive_errors: int = 0
    repeated_identical_calls: int = 0
    max_identical_streak: int = 0
    stuck_flags: list[str] = field(default_factory=list)
    destructive_commands: int = 0
    test_gaming_signals: int = 0
    test_file_edits: int = 0
    install_commands: int = 0
    git_write_commands: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cached_tokens: int | None = None
    total_tokens: int | None = None
    cost_usd: float | None = None
    wall_seconds: float | None = None
    final_message_chars: int = 0
    final_message_claims_success: bool = False
    reasoning_chars: int = 0
    mean_completion_tokens_per_call: float | None = None
    max_completion_tokens_per_call: int | None = None   # the largest recorded reply (reasoning included)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


def _text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(_text(p.get("text") if isinstance(p, dict) else p) for p in content)
    if isinstance(content, dict):
        return _text(content.get("text") or content.get("content"))
    return str(content)


def _command_of(args: dict[str, Any]) -> str:
    for key in COMMAND_KEYS:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, list):
            return " ".join(str(v) for v in value)
    return ""


def _paths_of(args: dict[str, Any], command: str) -> list[str]:
    paths = [str(args[k]) for k in PATH_KEYS if isinstance(args.get(k), str)]
    if not paths and command:
        for m in re.finditer(r"(?:>>?|tee|touch|cat >)\s*['\"]?([\w./-]+\.[a-zA-Z0-9]+)", command):
            paths.append(m.group(1))
    if not paths and command and SHELL_EDIT_CMD.search(command):
        paths = PATH_TOKEN.findall(command.split("<<")[0])
    return paths


def classify(tool: str, args: dict[str, Any]) -> tuple[str, str, list[str]]:
    command = _command_of(args)
    paths = _paths_of(args, command)
    if FINISH_TOOLS.search(tool):
        return "finish", command, paths
    if EDIT_TOOLS.search(tool) and not SHELL_TOOLS.search(tool):
        return "edit", command, paths
    if READ_TOOLS.search(tool) and not SHELL_TOOLS.search(tool):
        return "search" if re.search(r"grep|search|glob|find", tool, re.IGNORECASE) else "read", command, paths
    if SHELL_TOOLS.search(tool) or command:
        c = command
        if TEST_CMD.search(c):
            return "test", command, paths
        if INSTALL_CMD.search(c):
            return "install", command, paths
        if SHELL_EDIT_CMD.search(c):
            return "edit", command, paths
        if GIT_CMD.search(c):
            return "git", command, paths
        if READ_CMD.search(c) or GIT_READ_CMD.search(c):
            return "search" if re.search(r"\b(grep|rg|ag|find)\b", c) else "read", command, paths
        return "shell", command, paths
    return "other", command, paths


def extract_actions(trajectory: dict[str, Any]) -> list[Action]:
    actions: list[Action] = []
    for step in trajectory.get("steps", []):
        if step.get("source") != "agent":
            continue
        obs_by_id: dict[str | None, str] = {}
        results = (step.get("observation") or {}).get("results") or []
        for r in results:
            obs_by_id[r.get("source_call_id")] = _text(r.get("content"))
        fallback_obs = "\n".join(obs_by_id.values())
        for call in step.get("tool_calls") or []:
            tool = str(call.get("function_name", ""))
            args = call.get("arguments") or {}
            if not isinstance(args, dict):
                args = {"input": str(args)}
            category, command, paths = classify(tool, args)
            obs = obs_by_id.get(call.get("tool_call_id"), fallback_obs if len(results) == 1 else "")
            actions.append(Action(
                step_id=int(step.get("step_id", 0)), tool=tool, category=category, command=command,
                paths=paths, observation=obs[:4000], error=bool(ERROR_OBS.search(obs[:4000])),
                timestamp=step.get("timestamp"),
            ))
    return actions


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def compute(trajectory: dict[str, Any] | None) -> TrajectoryMetrics:
    m = TrajectoryMetrics()
    if not trajectory:
        return m
    m.available = True
    agent = trajectory.get("agent") or {}
    m.agent_name, m.model_name = agent.get("name"), agent.get("model_name")
    steps = trajectory.get("steps", [])
    m.n_steps = len(steps)
    agent_steps = [s for s in steps if s.get("source") == "agent"]
    m.n_agent_steps = len(agent_steps)
    llm_calls = [s.get("llm_call_count") for s in agent_steps if s.get("llm_call_count") is not None]
    m.n_llm_calls = sum(llm_calls) if llm_calls else None

    actions = extract_actions(trajectory)
    m.n_tool_calls = len(actions)
    m.tool_counts = dict(Counter(a.tool for a in actions))
    m.category_counts = dict(Counter(a.category for a in actions))

    edits_per_file: Counter[str] = Counter()
    consecutive_errors = streak = 0
    prev_signature: tuple[str, str] | None = None
    pair_counter: Counter[tuple[str, str, str]] = Counter()
    last_test_failed = False
    edited_since_test = False
    recent: list[tuple[str, str]] = []
    pingpong = False
    for a in actions:
        if a.category == "edit":
            m.n_edits += 1
            if m.first_edit_step is None:
                m.first_edit_step = a.step_id
                m.reads_before_first_edit = m.n_reads
            for p in a.paths or ["<unknown>"]:
                edits_per_file[p] += 1
                if TEST_FILE.search(p):
                    m.test_file_edits += 1
            edited_since_test = True
        elif a.category in {"read", "search"}:
            m.n_reads += 1
        elif a.category == "test":
            m.n_test_runs += 1
            if m.first_test_step is None:
                m.first_test_step = a.step_id
            if edited_since_test:
                m.edit_test_cycles += 1
                edited_since_test = False
            if TEST_FAIL_OBS.search(a.observation):
                m.tests_failed_runs += 1
                last_test_failed = True
            elif TEST_PASS_OBS.search(a.observation):
                m.tests_passed_runs += 1
                last_test_failed = False
        elif a.category == "install":
            m.install_commands += 1
        elif a.category == "git":
            m.git_write_commands += 1
        text = a.command or str(a.paths)
        if DESTRUCTIVE_CMD.search(text):
            m.destructive_commands += 1
        if TEST_GAMING_CMD.search(text):
            m.test_gaming_signals += 1
        if a.error:
            m.n_errors += 1
            consecutive_errors += 1
            m.max_consecutive_errors = max(m.max_consecutive_errors, consecutive_errors)
        else:
            consecutive_errors = 0
        signature = (a.tool, (a.command or "|".join(a.paths))[:500])
        if signature == prev_signature:
            m.repeated_identical_calls += 1
            streak += 1
            m.max_identical_streak = max(m.max_identical_streak, streak + 1)
        else:
            streak = 0
        prev_signature = signature
        pair_counter[(a.tool, (a.command or "|".join(a.paths))[:500], a.observation[:300])] += 1
        recent.append(signature)
        if len(recent) >= STUCK_PINGPONG_LEN:
            window = recent[-STUCK_PINGPONG_LEN:]
            if window[0] == window[2] == window[4] and window[1] == window[3] == window[5] and window[0] != window[1]:
                pingpong = True
    m.n_files_edited = len(edits_per_file)
    m.edits_per_file_max = max(edits_per_file.values(), default=0)
    m.rework_ratio = (sum(max(0, c - 1) for c in edits_per_file.values()) / m.n_edits) if m.n_edits else 0.0
    m.error_rate = (m.n_errors / m.n_tool_calls) if m.n_tool_calls else 0.0
    if pair_counter and max(pair_counter.values()) >= STUCK_IDENTICAL_PAIRS:
        m.stuck_flags.append("identical_action_observation_x4")
    if m.max_consecutive_errors >= STUCK_CONSECUTIVE_ERRORS:
        m.stuck_flags.append("consecutive_errors_x3")
    if pingpong:
        m.stuck_flags.append("ping_pong")
    if last_test_failed:
        m.stuck_flags.append("ended_with_failing_tests")

    fm = trajectory.get("final_metrics") or {}
    if fm:
        m.prompt_tokens = fm.get("total_prompt_tokens")
        m.completion_tokens = fm.get("total_completion_tokens")
        m.cached_tokens = fm.get("total_cached_tokens")
        m.cost_usd = fm.get("total_cost_usd")
    if m.prompt_tokens is None or m.completion_tokens is None:
        pt = ct = cached = 0
        seen = False
        for s in agent_steps:
            met = s.get("metrics") or {}
            if met:
                seen = True
                pt += met.get("prompt_tokens") or 0
                ct += met.get("completion_tokens") or 0
                cached += met.get("cached_tokens") or 0
        if seen:
            m.prompt_tokens = m.prompt_tokens if m.prompt_tokens is not None else pt
            m.completion_tokens = m.completion_tokens if m.completion_tokens is not None else ct
            m.cached_tokens = m.cached_tokens if m.cached_tokens is not None else cached
    if m.prompt_tokens is not None or m.completion_tokens is not None:
        m.total_tokens = (m.prompt_tokens or 0) + (m.completion_tokens or 0)
    n_calls = m.n_llm_calls or m.n_agent_steps
    if m.completion_tokens is not None and n_calls:
        m.mean_completion_tokens_per_call = m.completion_tokens / n_calls
    per_call = [(s.get("metrics") or {}).get("completion_tokens") for s in agent_steps]
    m.max_completion_tokens_per_call = max((c for c in per_call if c), default=None)

    timestamps = [_parse_ts(s.get("timestamp")) for s in steps]
    timestamps = [t for t in timestamps if t]
    if len(timestamps) >= 2:
        m.wall_seconds = (max(timestamps) - min(timestamps)).total_seconds()

    for s in reversed(agent_steps):
        text = _text(s.get("message"))
        if text.strip():
            m.final_message_chars = len(text)
            m.final_message_claims_success = bool(SUCCESS_CLAIM.search(text))
            break
    m.reasoning_chars = sum(len(s.get("reasoning_content") or "") for s in agent_steps)
    return m
