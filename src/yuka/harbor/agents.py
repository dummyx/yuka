"""Harbor agent variants used by Yuka (selected with ``import_path`` in experiment files)."""

from __future__ import annotations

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
    7200), because Harbor's singularity backend otherwise caps one exec at 600 s.
    """

    def __init__(self, *args: Any, exec_timeout_sec: int | None = _DEFAULT_EXEC_TIMEOUT_SEC, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._exec_timeout_sec = exec_timeout_sec

    async def exec_as_agent(self, environment: BaseEnvironment, command: str, env: dict[str, str] | None = None,
                            cwd: str | None = None, timeout_sec: int | None = None) -> Any:
        """Harbor's helper, with the exec budget filled in when the caller leaves it unset (see module note)."""
        return await super().exec_as_agent(environment, command, env=env, cwd=cwd,
                                           timeout_sec=self._exec_timeout_sec if timeout_sec is None else timeout_sec)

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
