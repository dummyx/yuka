"""Harbor agent variants used by Yuka (selected with ``import_path`` in experiment files)."""

from __future__ import annotations

import asyncio
import base64
import shlex
from typing import Any

from harbor.agents.base import BaseAgent
from harbor.agents.installed.mini_swe_agent import _MINI_SWE_AGENT_PYTHON_VERSION, MiniSweAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

# Printed by the probe when the task image already ships the toolchain (images/base/Dockerfile).
_PREBAKED_MARK = "YUKA_MSWEA_PREBAKED"

# Harbor 0.25's singularity backend runs every `exec` as one HTTP request to its in-sandbox exec
# server with a 600 s timeout unless the caller passes `timeout_sec`; mini-swe-agent is a single
# long `exec`, so on TSUBAME every step longer than 10 min died with a misleading
# "Agent execution timed out after 1800.0 seconds" (14 of 42 mswea chain steps on 2026-10-30,
# none for Terminus-2, which issues many short tmux execs). The task's agent timeout (Harbor's
# asyncio.wait_for) must stay the binding limit, so the exec budget is set well above it.
_DEFAULT_EXEC_TIMEOUT_SEC = 7200

# Harbor's agent timeout only cancels the awaiting coroutine: the exec server inside the sandbox
# keeps running `timeout <exec budget> bash -c "mini-swe-agent ..."`, so a timed-out step's agent
# survived into the next step of the same chain (shared environment), kept editing /app and
# overwrote the next step's trajectory file (8 of 48 chain steps on 2026-11-02, job 9229517).
# On cancellation the wrapper therefore kills the agent's process groups in the sandbox first.
# procps is not in the task images, so the scan goes through /proc with the python3 every task
# image has. The mark travels base64-encoded: the exec server wraps the killer itself in
# `timeout ... bash -c "<command>"`, and a literal mark in that command line would make the
# killer match (and kill) its own process group. Printed by the killer: processes found, left.
_AGENT_CMDLINE_MARK = "mini-swe-agent --yolo"
_KILL_TIMEOUT_SEC = 30
_KILL_SCRIPT = r'''
import base64, os, signal, time, sys
mark = base64.b64decode(sys.argv[1]).decode()
def pids():
    found = []
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == os.getpid():
            continue
        try:
            cmd = open(f"/proc/{d}/cmdline", "rb").read().replace(b"\0", b" ")
        except OSError:
            continue
        if mark.encode() in cmd:
            found.append(int(d))
    return found
first = pids()
for sig in (signal.SIGTERM, signal.SIGKILL):
    for pid in pids():
        try:
            os.killpg(os.getpgid(pid), sig)
        except OSError:
            try:
                os.kill(pid, sig)
            except OSError:
                pass
    time.sleep(3)
print(len(first), len(pids()))
'''


class MiniSweAgentMcpFix(MiniSweAgent):
    """mini-swe-agent whose toolchain also contains the ``mcp`` package, pre-baked when possible.

    Observed 2026-10-28 with Harbor 0.25 / mini-swe-agent 2.4.6 and latest: LiteLLM's
    chat-completions path imports ``litellm.responses.mcp`` which needs ``mcp``, and the
    ``litellm[mcp]`` extra Harbor requests does not pull it in, so every run died with
    ``ModuleNotFoundError: No module named 'mcp'``. This subclass re-runs the tool install
    with ``--with mcp`` on top of Harbor's own install.

    When the image already contains the toolchain (``yuka-base`` bakes mini-swe-agent with
    ``mcp`` into ``/root/.local``), the whole install is skipped: Harbor's Apptainer sandboxes
    on TSUBAME have a 64 MiB writable overlay and no guaranteed DNS, so a 300 MB ``uv tool
    install`` at trial start cannot work there. If ``version`` is pinned, the pre-baked
    version must match or the normal install runs. Everything else (options, ATIF
    conversion, model connection) is inherited; ``name()`` stays ``mini-swe-agent``.

    It also passes an explicit ``timeout_sec`` to every exec (kwarg ``exec_timeout_sec``, default
    7200), because Harbor's singularity backend otherwise caps one exec at 600 s, and it kills the
    agent's processes in the sandbox when Harbor cancels the step (agent timeout), because the exec
    budget alone would let the agent run on into the chain's next step (see module note).
    """

    def __init__(self, *args: Any, exec_timeout_sec: int | None = _DEFAULT_EXEC_TIMEOUT_SEC, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._exec_timeout_sec = exec_timeout_sec

    async def exec_as_agent(self, environment: BaseEnvironment, command: str, env: dict[str, str] | None = None,
                            cwd: str | None = None, timeout_sec: int | None = None) -> Any:
        """Harbor's helper, with the exec budget filled in when the caller leaves it unset (see module note)."""
        return await super().exec_as_agent(environment, command, env=env, cwd=cwd,
                                           timeout_sec=self._exec_timeout_sec if timeout_sec is None else timeout_sec)

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        """Harbor's run, plus a kill of the sandboxed agent when the step is cancelled (agent timeout)."""
        try:
            await super().run(instruction, environment, context)
        except asyncio.CancelledError:
            await asyncio.shield(self._kill_agent_processes(environment))
            raise

    async def _kill_agent_processes(self, environment: BaseEnvironment) -> str:
        """TERM then KILL every process group in the sandbox whose command line is the agent's.

        Returns the killer's output (``"<found> <left>"``) or the failure, for the trial log; never
        raises, since it runs while the step's cancellation is already propagating.
        """
        mark = base64.b64encode(_AGENT_CMDLINE_MARK.encode()).decode()
        command = f"python3 -c {shlex.quote(_KILL_SCRIPT)} {mark}"
        try:
            result = await environment.exec(command=command, timeout_sec=_KILL_TIMEOUT_SEC)
            out = (getattr(result, "stdout", "") or "").strip()
            self.logger.warning(f"step cancelled: killed sandboxed mini-swe-agent processes (found, left): {out}")
            return out
        except Exception as exc:  # noqa: BLE001 - best effort during cancellation
            self.logger.warning(f"step cancelled: could not kill sandboxed mini-swe-agent processes: {exc!r}")
            return f"error: {exc!r}"

    async def _prebaked_version(self, environment: BaseEnvironment) -> str | None:
        result = await self.exec_as_agent(
            environment,
            command=(
                'export PATH="$HOME/.local/bin:$PATH"; '
                'py="$HOME/.local/share/uv/tools/mini-swe-agent/bin/python"; '
                'if command -v mini-swe-agent >/dev/null 2>&1 && "$py" -c \'import mcp.types\' >/dev/null 2>&1; '
                # `mini-swe-agent --version` is not an option in 2.x; ask the installed distribution instead.
                f'then echo "{_PREBAKED_MARK} $("$py" -c \'from importlib.metadata import version; print(version("mini-swe-agent"))\' 2>/dev/null)"; fi; true'
            ),
        )
        out = getattr(result, "stdout", "") or ""
        for line in out.splitlines():
            if line.startswith(_PREBAKED_MARK):
                return line[len(_PREBAKED_MARK):].strip()  # e.g. "2.4.6"; "" when unknown
        return None

    async def install(self, environment: BaseEnvironment) -> None:
        baked = await self._prebaked_version(environment)
        if baked is not None and (not self._version or baked == self._version):
            self.logger.info(f"mini-swe-agent {baked or '(unknown version)'} pre-baked in image; skipping install")
            return
        await super().install(environment)
        version_spec = f"=={self._version}" if self._version else ""
        python_version = shlex.quote(_MINI_SWE_AGENT_PYTHON_VERSION)
        await self.exec_as_agent(
            environment,
            command=(
                'export PATH="$HOME/.local/bin:$PATH" && '
                f"uv tool install --python {python_version} mini-swe-agent{version_spec} "
                "--with 'litellm[mcp]' --with orjson --with fastapi --with mcp && "
                "mini-swe-agent --help >/dev/null && "
                "$HOME/.local/share/uv/tools/mini-swe-agent/bin/python -c 'import mcp.types'"
            ),
        )


_SLOW_MARK = "YUKA_SLOW_EXEC_OK"


class SlowExecAgent(BaseAgent):
    """Modelless rehearsal agent: one exec that outlives the backend's default exec timeout.

    Used by ``configs/experiments/tsubame-rehearsal-exec.yaml`` to prove, without a model or a
    GPU, that a single long ``exec`` survives on the sandbox backend in use (Harbor's singularity
    backend caps one exec at 600 s unless ``timeout_sec`` is passed). It sleeps ``sleep_sec``
    (default 660, just past the cap) inside one exec with the same budget as
    :class:`MiniSweAgentMcpFix`, then raises if the exec did not return normally, so the trial
    records an exception the post-job check can see. Rewards are meaningless for this agent.
    """

    @staticmethod
    def name() -> str:
        return "slow-exec"

    def version(self) -> str:
        return "1.0.0"

    def __init__(self, *args: Any, sleep_sec: int = 660, exec_timeout_sec: int | None = _DEFAULT_EXEC_TIMEOUT_SEC,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._sleep_sec = int(sleep_sec)
        self._exec_timeout_sec = exec_timeout_sec

    async def setup(self, environment: BaseEnvironment) -> None:
        return None

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        result = await environment.exec(command=f"sleep {self._sleep_sec} && echo {_SLOW_MARK}",
                                        timeout_sec=self._exec_timeout_sec)
        out = getattr(result, "stdout", "") or ""
        if _SLOW_MARK not in out:
            raise RuntimeError(f"slow exec of {self._sleep_sec}s did not complete normally "
                               f"(rc={getattr(result, 'return_code', '?')}, stdout={out[-200:]!r}); "
                               "the sandbox backend cuts long execs short")
