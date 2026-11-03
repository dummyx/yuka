"""Yuka's mini-swe-agent wrapper: exec budget and pre-baked toolchain detection."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from yuka.harbor.agents import (
    _PREBAKED_MARK,
    _SLOW_MARK,
    _ZOMBIE_REPORT,
    MiniSweAgentMcpFix,
    SlowExecAgent,
    ZombieRehearsalAgent,
)


class FakeEnv:
    """Records exec calls; answers the pre-baked probe."""

    def __init__(self):
        self.calls = []

    async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
        self.calls.append({"command": command, "timeout_sec": timeout_sec})
        out = f"{_PREBAKED_MARK} 2.4.6\n" if _PREBAKED_MARK in command else ""
        return SimpleNamespace(return_code=0, stdout=out, stderr="")


def _agent(**kw):
    kw.setdefault("version", "2.4.6")
    return MiniSweAgentMcpFix(logs_dir="/tmp/yuka-test-logs", model_name="openai/x", **kw)


def test_exec_gets_a_budget_above_the_singularity_default():
    # Harbor's singularity backend times one exec out after 600 s unless timeout_sec is set;
    # mini-swe-agent is a single exec, so every call must carry a budget above the task's agent timeout.
    env = FakeEnv()
    asyncio.run(_agent()._prebaked_version(env))
    assert env.calls and all(c["timeout_sec"] == 7200 for c in env.calls)

    env = FakeEnv()
    asyncio.run(_agent(exec_timeout_sec=3600).exec_as_agent(env, command="true"))
    assert env.calls[-1]["timeout_sec"] == 3600
    asyncio.run(_agent().exec_as_agent(env, command="true", timeout_sec=5))
    assert env.calls[-1]["timeout_sec"] == 5, "an explicit per-call timeout wins"


def test_prebaked_toolchain_skips_install():
    env = FakeEnv()
    asyncio.run(_agent().install(env))
    assert len(env.calls) == 1 and "uv tool install" not in env.calls[0]["command"]


@pytest.mark.parametrize("version", ["2.4.5", None])
def test_probe_reports_the_baked_version(version):
    env = FakeEnv()
    assert asyncio.run(_agent(version=version)._prebaked_version(env)) == "2.4.6"


def test_slow_exec_agent_passes_budget_and_fails_on_truncation():
    class Env(FakeEnv):
        ok = True

        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            return SimpleNamespace(return_code=0 if self.ok else 124, stdout=f"{_SLOW_MARK}\n" if self.ok else "", stderr=None)

    env = Env()
    agent = SlowExecAgent(logs_dir="/tmp/yuka-test-logs", sleep_sec=5)
    asyncio.run(agent.run("x", env, None))
    assert env.calls[0]["timeout_sec"] == 7200 and env.calls[0]["command"].startswith("sleep 5 ")
    env.ok = False
    with pytest.raises(RuntimeError, match="cuts long execs short"):
        asyncio.run(agent.run("x", env, None))
    assert SlowExecAgent.name() == "slow-exec"


def test_cancelled_step_kills_the_sandboxed_agent(monkeypatch):
    # Harbor's agent timeout cancels the awaiting coroutine only; the exec server keeps the agent
    # running inside the sandbox, into the chain's next step. The wrapper must kill it and re-raise.
    from harbor.agents.installed.mini_swe_agent import MiniSweAgent

    class Env(FakeEnv):
        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            return SimpleNamespace(return_code=0, stdout="2 0\n", stderr="")

    async def cancelled_run(self, instruction, environment, context):
        raise asyncio.CancelledError

    monkeypatch.setattr(MiniSweAgent, "run", cancelled_run)
    env = Env()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_agent().run("do it", env, context=None))
    assert len(env.calls) == 1
    kill = env.calls[0]
    import base64

    assert "python3 -c" in kill["command"] and "/proc" in kill["command"] and "SIGKILL" in kill["command"]
    assert kill["command"].rstrip().endswith(" kill " + base64.b64encode(b"mini-swe-agent --yolo").decode())
    # the exec server wraps this command in `bash -c`; a literal mark there would make the killer
    # match its own wrapper
    assert "mini-swe-agent --yolo" not in kill["command"]
    assert kill["timeout_sec"] == 30, "the kill must not inherit the 7200 s exec budget"


def test_normal_run_does_not_kill_anything(monkeypatch):
    from harbor.agents.installed.mini_swe_agent import MiniSweAgent

    async def quiet_run(self, instruction, environment, context):
        return None

    monkeypatch.setattr(MiniSweAgent, "run", quiet_run)
    env = FakeEnv()
    asyncio.run(_agent().run("do it", env, context=None))
    assert env.calls == []


def test_kill_failure_is_logged_not_raised():
    class BrokenEnv(FakeEnv):
        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            raise RuntimeError("sandbox gone")

    out = asyncio.run(_agent()._kill_agent_processes(BrokenEnv()))
    assert out.startswith("error:")


def test_zombie_rehearsal_reports_leftovers_and_blocks_until_cancelled(tmp_path):
    import base64

    class Env(FakeEnv):
        left = "0"
        block = False

        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            if " count " in command:
                return SimpleNamespace(return_code=0, stdout=f"{self.left} {self.left}\n", stderr="")
            if " kill " in command:
                return SimpleNamespace(return_code=0, stdout="3 0\n", stderr="")
            if self.block:
                await asyncio.Event().wait()   # the stand-in agent never returns on its own
            return SimpleNamespace(return_code=0, stdout="", stderr="")

    agent = ZombieRehearsalAgent(logs_dir=tmp_path)
    assert ZombieRehearsalAgent.name() == "zombie-rehearsal"
    ZombieRehearsalAgent.check_model_credentials(None, kwargs={}, env={})   # modelless: Harbor's pre-run check must pass

    # clean sandbox, stand-in returns early (only possible when the agent timeout did not fire)
    env = Env()
    with pytest.raises(RuntimeError, match="before Harbor's agent timeout"):
        asyncio.run(agent.run("x", env, None))
    assert (tmp_path / _ZOMBIE_REPORT).read_text() == "0\n"
    count, stand_in = env.calls
    assert " count " in count["command"] and count["timeout_sec"] == 30
    for mark in (b"mini-swe-agent --yolo", b"sleep 36000"):
        assert base64.b64encode(mark).decode() in count["command"]
    assert "exec -a 'mini-swe-agent --yolo' bash -c 'sleep 36000 & wait'" in stand_in["command"] and stand_in["timeout_sec"] == 7200

    # leftovers from the previous step: report them and fail the step
    env = Env()
    env.left = "2"
    with pytest.raises(RuntimeError, match="2 agent processes survived"):
        asyncio.run(agent.run("x", env, None))
    assert (tmp_path / _ZOMBIE_REPORT).read_text() == "2\n" and len(env.calls) == 1

    # Harbor's agent timeout cancels the step while the stand-in blocks: the kill must run
    async def harbor_like():
        await asyncio.wait_for(agent.run("x", env, None), timeout=0.2)

    env = Env()
    env.block = True
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(harbor_like())
    assert [(" count " in c["command"], " kill " in c["command"]) for c in env.calls] == [(True, False), (False, False), (False, True)]
