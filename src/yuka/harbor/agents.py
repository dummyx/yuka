"""Harbor agent variants used by Yuka (selected with ``import_path`` in experiment files)."""

from __future__ import annotations

import asyncio
import base64
import shlex
from pathlib import Path
from typing import Any

from harbor.agents.base import BaseAgent
from harbor.agents.installed.mini_swe_agent import _MINI_SWE_AGENT_PYTHON_VERSION, MiniSweAgent
from harbor.agents.terminus_2.terminus_2 import Terminus2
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
# On cancellation the wrapper therefore kills the agent's processes in the sandbox first.
# procps is not in the task images, so the scan goes through /proc with the python3 every task
# image has. The mark travels base64-encoded: the exec server wraps the killer itself in
# `timeout ... bash -c "<command>"`, and a literal mark in that command line would make the
# killer match (and kill) its own wrapper. Killing goes by pid over the matched processes and
# their descendants (the agent's own bash commands carry no mark), not by process group: with the
# singularity exec server every exec is its own group because GNU `timeout` calls setpgid, but no
# other backend promises that, and the exec server must survive. A mark of the form ``pid:<n>``
# matches that process itself instead of a command line (Terminus-2's tmux pane shells, whose
# command line is just ``bash --login``). Printed: processes found, left.
_AGENT_CMDLINE_MARK = "mini-swe-agent --yolo"
_KILL_TIMEOUT_SEC = 30
# argv: <count|kill> <base64 mark>...   (a mark "pid:<n>" names a process instead of a command line)
_PROC_SCAN_SCRIPT = r'''
import base64, os, signal, sys, time
mode, marks = sys.argv[1], [base64.b64decode(m) for m in sys.argv[2:]]
pids = {int(m[4:]) for m in marks if m.startswith(b"pid:")}
marks = [m for m in marks if not m.startswith(b"pid:")]
me = os.getpid()
def procs():
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            cmd = open(f"/proc/{d}/cmdline", "rb").read().replace(b"\0", b" ")
            stat = open(f"/proc/{d}/stat").read()
        except OSError:
            continue
        out[int(d)] = (int(stat[stat.rindex(")") + 2:].split()[1]), cmd)
    return out
def targets():
    ps = procs()
    mine, p = set(), me
    while p in ps and p not in mine:
        mine.add(p)
        p = ps[p][0]
    hit = {pid for pid, (_, cmd) in ps.items() if pid not in mine and (pid in pids or any(m in cmd for m in marks))}
    grow = True
    while grow:
        grow = False
        for pid, (ppid, _) in ps.items():
            if ppid in hit and pid not in hit and pid not in mine:
                hit.add(pid)
                grow = True
    return hit
first = targets()
if mode == "kill":
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in targets():
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        time.sleep(3)
print(len(first), len(targets()))
'''


async def _scan_sandbox(environment: BaseEnvironment, mode: str, marks: tuple[str, ...]) -> str:
    """Run the /proc scan in the sandbox (``count`` or ``kill``); returns ``"<found> <left>"`` (see module note)."""
    args = " ".join(base64.b64encode(m.encode()).decode() for m in marks)
    command = f"python3 -c {shlex.quote(_PROC_SCAN_SCRIPT)} {mode} {args}"
    result = await environment.exec(command=command, timeout_sec=_KILL_TIMEOUT_SEC)
    return (getattr(result, "stdout", "") or "").strip()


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
            await self._run_agent(instruction, environment, context)
        except asyncio.CancelledError:
            await asyncio.shield(self._kill_agent_processes(environment))
            raise

    async def _run_agent(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        """The agent proper (Harbor's run); :class:`ZombieRehearsalAgent` swaps in a stand-in."""
        await super().run(instruction, environment, context)

    async def _scan_sandbox(self, environment: BaseEnvironment, mode: str, marks: tuple[str, ...]) -> str:
        """Run the /proc scan in the sandbox; returns ``"<found> <left>"`` (see module note)."""
        return await _scan_sandbox(environment, mode, marks)

    async def _kill_agent_processes(self, environment: BaseEnvironment) -> str:
        """TERM then KILL every process in the sandbox whose command line is the agent's, and its children.

        Returns the killer's output (``"<found> <left>"``) or the failure, for the trial log; never
        raises, since it runs while the step's cancellation is already propagating.
        """
        try:
            out = await self._scan_sandbox(environment, "kill", (_AGENT_CMDLINE_MARK,))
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


_ZOMBIE_SLEEP_SEC = 36000
_ZOMBIE_CHILD_MARK = f"sleep {_ZOMBIE_SLEEP_SEC}"
_ZOMBIE_REPORT = "zombies_left.txt"


class ZombieRehearsalAgent(MiniSweAgentMcpFix):
    """Modelless rehearsal agent that times out on purpose, to exercise the kill on cancellation.

    The oracle rehearsal never times out, so it cannot show that a cancelled step's agent is gone
    before the chain's next step starts (the defect of 2026-11-02). On every step this agent first
    counts the processes left over from the previous step (the agent mark and its stand-in's
    child), writes the count to ``zombies_left.txt`` in the step's agent dir and raises when it is
    not zero. Then it starts a stand-in for the agent, a bash whose argv[0] is the agent mark with a
    long-sleeping child that carries no mark (like the agent's own commands), and waits on that exec
    until Harbor's agent timeout cancels the step. Run it on a chain task under a small
    ``agent_timeout_multiplier`` (``configs/experiments/tsubame-rehearsal-zombie.yaml``): every step
    records an ``AgentTimeoutError`` by design and rewards are meaningless; the check is that every
    ``zombies_left.txt`` reads 0. No model, no GPU, no toolchain needed.
    """

    @staticmethod
    def name() -> str:
        return "zombie-rehearsal"

    @classmethod
    def check_model_credentials(cls, connection: Any, *, kwargs: Any, env: Any, explicit_env: Any = None) -> None:
        return None   # no model: Harbor's pre-run check would otherwise demand MSWEA_API_KEY

    async def setup(self, environment: BaseEnvironment) -> None:
        return None

    async def _run_agent(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        out = await self._scan_sandbox(environment, "count", (_AGENT_CMDLINE_MARK, _ZOMBIE_CHILD_MARK))
        left = int(out.split()[-1]) if out.split() and out.split()[-1].isdigit() else -1
        Path(self.logs_dir).mkdir(parents=True, exist_ok=True)
        (Path(self.logs_dir) / _ZOMBIE_REPORT).write_text(f"{left}\n")
        self.logger.warning(f"zombie rehearsal: {left} agent processes left over from the previous step (scan: {out!r})")
        if left != 0:
            raise RuntimeError(f"{left} agent processes survived the previous step's cancellation (scan: {out!r})")
        stand_in = f"exec -a {shlex.quote(_AGENT_CMDLINE_MARK)} bash -c {shlex.quote(f'{_ZOMBIE_CHILD_MARK} & wait')}"
        await self.exec_as_agent(environment, command=stand_in)
        raise RuntimeError("the stand-in agent returned before Harbor's agent timeout fired; "
                           "lower agent_timeout_multiplier or raise the stand-in's sleep")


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


# Terminus-2 keeps one tmux session per trial (Harbor calls setup() once, run() once per chain step)
# and nothing in Harbor ever kills it: TmuxSession.stop() only closes the asciinema recording. On
# an agent timeout the step's coroutine is cancelled, but the command the model last typed into the
# pane keeps running, and the next step's keystrokes go into that same pane, into that command's
# stdin. The wrapper below kills the pane's processes and the session on cancellation and starts
# a fresh session when the next step finds the old one gone.
_T2_STAND_IN_MARK = "YUKA_TERMINUS2_STAND_IN"


class Terminus2KillOnCancel(Terminus2):
    """Terminus-2 whose tmux session dies with a cancelled step and is recreated for the next one.

    ``name()`` stays ``terminus-2`` (it is also the tmux session name), so Harbor's model-info
    handling, the prompt templates and the analysis see a plain Terminus-2. On
    ``asyncio.CancelledError`` (Harbor's agent timeout) the wrapper lists the session's pane shells,
    TERM-then-KILLs them and every descendant through the /proc scan, then kills the tmux session;
    the next ``run()`` sees a dead session and calls ``setup()`` again (a new TmuxSession, fresh
    pane log and incremental-output state). Everything else is inherited.
    """

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        if self._session is not None and not await self._session.is_session_alive():
            self.logger.warning("tmux session from the previous step is gone (killed after a timeout); starting a new one")
            await self.setup(environment)
        try:
            await self._run_agent(instruction, environment, context)
        except asyncio.CancelledError:
            await asyncio.shield(self._kill_session(environment))
            raise

    async def _run_agent(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        """Harbor's run; :class:`Terminus2ZombieRehearsalAgent` keeps it and swaps the agent loop."""
        await super().run(instruction, environment, context)

    async def _kill_session(self, environment: BaseEnvironment) -> str:
        """Kill the pane shells (and descendants) of this agent's tmux session, then the session itself.

        Returns ``"<panes> <found> <left>"`` or the failure, for the trial log; never raises, since
        it runs while the step's cancellation is already propagating.
        """
        name = shlex.quote(self.name())
        try:
            panes = await environment.exec(command=f"tmux list-panes -s -t {name} -F '#{{pane_pid}}' 2>/dev/null; true",
                                           timeout_sec=_KILL_TIMEOUT_SEC)
            pids = [p for p in (getattr(panes, "stdout", "") or "").split() if p.isdigit()]
            out = await _scan_sandbox(environment, "kill", tuple(f"pid:{p}" for p in pids)) if pids else "0 0"
            await environment.exec(command=f"tmux kill-session -t {name} 2>/dev/null; true", timeout_sec=_KILL_TIMEOUT_SEC)
            self.logger.warning(f"step cancelled: killed sandboxed Terminus-2 tmux session {name} (panes, processes found, left): {len(pids)} {out}")
            return f"{len(pids)} {out}"
        except Exception as exc:  # noqa: BLE001 - best effort during cancellation
            self.logger.warning(f"step cancelled: could not kill sandboxed Terminus-2 tmux session {name}: {exc!r}")
            return f"error: {exc!r}"


class Terminus2ZombieRehearsalAgent(Terminus2KillOnCancel):
    """Modelless Terminus-2 rehearsal agent that times out on purpose (the tmux analogue of
    :class:`ZombieRehearsalAgent`).

    On every step it first counts the processes left over from the previous step (the stand-in's
    mark and its sleeping child) and checks the tmux session is alive, writes the count to
    ``zombies_left.txt`` in the step's agent dir and raises when it is not zero. Then it types a
    stand-in for a long-running command into the pane (a bash whose argv[0] carries the mark, with
    an unmarked sleeping child) and waits until Harbor's agent timeout cancels the step. Run it on a
    chain under a small ``agent_timeout_multiplier``
    (``configs/experiments/tsubame-rehearsal-zombie-t2.yaml``); every step records an
    ``AgentTimeoutError`` by design and rewards are meaningless; the check is every count 0. No
    model, no GPU; tmux must be in the image (it is in yuka-base).
    """

    def __init__(self, logs_dir: Any, model_name: str | None = None, model_info: dict[str, Any] | None = None, **kwargs: Any) -> None:
        model_info = model_info or {"max_tokens": 131072, "max_input_tokens": 120000, "max_output_tokens": 8192,
                                    "input_cost_per_token": 0.0, "output_cost_per_token": 0.0}
        super().__init__(logs_dir=logs_dir, model_name=model_name or "openai/rehearsal", model_info=model_info, **kwargs)
        self._rehearsal_env: BaseEnvironment | None = None

    @staticmethod
    def name() -> str:
        return "terminus2-zombie-rehearsal"

    @classmethod
    def check_model_credentials(cls, connection: Any, *, kwargs: Any, env: Any, explicit_env: Any = None) -> None:
        return None   # no model: Harbor's pre-run check would otherwise demand an API key

    async def _run_agent(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        self._rehearsal_env = environment
        await super()._run_agent(instruction, environment, context)

    async def _run_agent_loop(self, initial_prompt: str, chat: Any, original_instruction: str = "") -> None:
        environment, session = self._rehearsal_env, self._session
        if environment is None or session is None:
            raise RuntimeError("rehearsal agent loop entered without an environment or a tmux session")
        out = await _scan_sandbox(environment, "count", (_T2_STAND_IN_MARK, _ZOMBIE_CHILD_MARK))
        left = int(out.split()[-1]) if out.split() and out.split()[-1].isdigit() else -1
        Path(self.logs_dir).mkdir(parents=True, exist_ok=True)
        (Path(self.logs_dir) / _ZOMBIE_REPORT).write_text(f"{left}\n")
        self.logger.warning(f"zombie rehearsal: {left} agent processes left over from the previous step (scan: {out!r})")
        if left != 0:
            raise RuntimeError(f"{left} agent processes survived the previous step's cancellation (scan: {out!r})")
        if not await session.is_session_alive():
            raise RuntimeError("the tmux session is not alive at the start of the step")
        stand_in = f"(exec -a {shlex.quote(_T2_STAND_IN_MARK)} bash -c {shlex.quote(f'{_ZOMBIE_CHILD_MARK} & wait')})"
        await session.send_keys([stand_in, "Enter"], block=False)
        await asyncio.sleep(_ZOMBIE_SLEEP_SEC)   # Harbor's agent timeout is expected to cancel this
        raise RuntimeError("the stand-in command outlived Harbor's agent timeout without being cancelled; "
                           "lower agent_timeout_multiplier")
