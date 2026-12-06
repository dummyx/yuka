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


# ---- Terminus-2: the tmux session must die with a cancelled step and come back for the next one


class FakeSession:
    def __init__(self, alive=True):
        self.alive = alive
        self.keys = []

    async def is_session_alive(self):
        return self.alive

    async def get_incremental_output(self):
        return "$ "

    async def send_keys(self, keys, block=False, min_timeout_sec=0.0, max_timeout_sec=180.0):
        self.keys.append(list(keys))


def _t2(**kw):
    from yuka.harbor.agents import Terminus2KillOnCancel

    return Terminus2KillOnCancel(logs_dir="/tmp/yuka-test-logs", model_name="openai/x",
                                model_info={"max_tokens": 131072, "max_input_tokens": 120000, "max_output_tokens": 8192,
                                            "input_cost_per_token": 0.0, "output_cost_per_token": 0.0}, **kw)


def test_cancelled_terminus_step_kills_the_pane_shells_and_the_session(monkeypatch):
    import base64

    from harbor.agents.terminus_2.terminus_2 import Terminus2

    class Env(FakeEnv):
        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            if "list-panes" in command:
                return SimpleNamespace(return_code=0, stdout="4242\n4243\n", stderr="")
            return SimpleNamespace(return_code=0, stdout="5 0\n", stderr="")

    async def cancelled_run(self, instruction, environment, context):
        raise asyncio.CancelledError

    monkeypatch.setattr(Terminus2, "run", cancelled_run)
    env = Env()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_t2().run("do it", env, context=None))
    panes, kill, kill_session = env.calls
    assert panes["command"].startswith("tmux list-panes -s -t terminus-2 -F '#{pane_pid}'")
    # the pane shells are `bash --login`: nothing in their command line to match, so they go by pid, descendants included
    assert "python3 -c" in kill["command"] and kill["command"].rstrip().endswith(
        " kill " + base64.b64encode(b"pid:4242").decode() + " " + base64.b64encode(b"pid:4243").decode())
    assert kill_session["command"].startswith("tmux kill-session -t terminus-2")
    assert all(c["timeout_sec"] == 30 for c in env.calls)


def test_terminus_without_panes_still_kills_the_session(monkeypatch):
    class Env(FakeEnv):
        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            return SimpleNamespace(return_code=1, stdout="", stderr="no server running")

    env = Env()
    out = asyncio.run(_t2()._kill_session(env))
    assert out == "0 0 0" and [("list-panes" in c["command"], "kill-session" in c["command"]) for c in env.calls] == [(True, False), (False, True)]


def test_terminus_kill_failure_is_logged_not_raised():
    class BrokenEnv(FakeEnv):
        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            raise RuntimeError("sandbox gone")

    assert asyncio.run(_t2()._kill_session(BrokenEnv())).startswith("error:")


def test_terminus_recreates_a_dead_session_before_the_next_step(monkeypatch):
    from harbor.agents.terminus_2.terminus_2 import Terminus2

    setups = []

    async def fake_setup(self, environment):
        setups.append(environment)
        self._session = FakeSession(alive=True)

    async def quiet_run(self, instruction, environment, context):
        return None

    monkeypatch.setattr(Terminus2, "setup", fake_setup)
    monkeypatch.setattr(Terminus2, "run", quiet_run)
    agent = _t2()
    env = FakeEnv()
    agent._session = FakeSession(alive=True)
    asyncio.run(agent.run("step 1", env, context=None))
    assert setups == [] and env.calls == []
    agent._session.alive = False   # the previous step timed out and the session was killed
    asyncio.run(agent.run("step 2", env, context=None))
    assert setups == [env] and agent._session.alive


def test_terminus_zombie_rehearsal_counts_leftovers_types_a_stand_in_and_blocks(tmp_path):
    import base64

    from yuka.harbor.agents import Terminus2ZombieRehearsalAgent

    class Env(FakeEnv):
        left = "0"

        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            if " count " in command:
                return SimpleNamespace(return_code=0, stdout=f"{self.left} {self.left}\n", stderr="")
            if "list-panes" in command:
                return SimpleNamespace(return_code=0, stdout="77\n", stderr="")
            return SimpleNamespace(return_code=0, stdout="3 0\n", stderr="")

    from harbor.models.agent.context import AgentContext

    agent = Terminus2ZombieRehearsalAgent(logs_dir=tmp_path)   # modelless: model_name and model_info default
    assert Terminus2ZombieRehearsalAgent.name() == "terminus2-zombie-rehearsal"
    Terminus2ZombieRehearsalAgent.check_model_credentials(None, kwargs={}, env={})
    agent._session = FakeSession()

    # leftovers from the previous step: report them and fail the step before typing anything
    env = Env()
    env.left = "2"
    with pytest.raises(RuntimeError, match="2 agent processes survived"):
        asyncio.run(agent.run("x", env, AgentContext()))
    assert (tmp_path / _ZOMBIE_REPORT).read_text() == "2\n" and len(env.calls) == 1 and agent._session.keys == []

    # clean sandbox: type the stand-in into the pane and block until Harbor's timeout cancels; then kill
    async def harbor_like():
        await asyncio.wait_for(agent.run("x", env, AgentContext()), timeout=0.2)

    env = Env()
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(harbor_like())
    assert (tmp_path / _ZOMBIE_REPORT).read_text() == "0\n"
    count = env.calls[0]
    for mark in (b"YUKA_TERMINUS2_STAND_IN", b"sleep 36000"):
        assert base64.b64encode(mark).decode() in count["command"]
    assert agent._session.keys == [["(exec -a YUKA_TERMINUS2_STAND_IN bash -c 'sleep 36000 & wait')", "Enter"]]
    assert [("list-panes" in c["command"], " kill " in c["command"], "kill-session" in c["command"]) for c in env.calls[1:]] == [
        (True, False, False), (False, True, False), (False, False, True)]
    assert base64.b64encode(b"pid:77").decode() in env.calls[2]["command"]


# --- Terminus-2 hidden length-retries (2026-11-08): Harbor's _query_llm calls itself after a reply cut at max_tokens.

def _t2_with_retrying_base(monkeypatch, tmp_path, capped_replies: int, **kw):
    """A Terminus-2 whose Harbor base `_query_llm` behaves like the OutputLengthExceededError handler: the
    first `capped_replies` replies of a turn are cut, and each cut reply re-queries through self._query_llm."""
    from harbor.agents.terminus_2.terminus_2 import Terminus2

    from yuka.harbor.agents import Terminus2KillOnCancel

    calls = []

    async def base_query(self, chat, prompt, original_instruction="", session=None):
        calls.append(prompt)
        if len(calls) <= capped_replies:
            return await self._query_llm(chat, f"re-issue {len(calls)}", original_instruction, session)
        return f"reply after {len(calls)} calls"

    monkeypatch.setattr(Terminus2, "_query_llm", base_query)
    agent = Terminus2KillOnCancel(logs_dir=tmp_path / "agent", model_name="openai/x",
                                 model_info={"max_tokens": 131072, "max_input_tokens": 120000, "max_output_tokens": 8192,
                                             "input_cost_per_token": 0.0, "output_cost_per_token": 0.0}, **kw)
    return agent, calls


def test_terminus_counts_length_retries_and_lets_a_short_chain_through(monkeypatch, tmp_path):
    agent, calls = _t2_with_retrying_base(monkeypatch, tmp_path, capped_replies=2, max_length_retries=2)
    out = asyncio.run(agent._query_llm(chat=None, prompt="turn 1"))
    assert out == "reply after 3 calls" and calls == ["turn 1", "re-issue 1", "re-issue 2"]
    assert agent._yuka_length_retries == 2 and agent._yuka_turns_with_retries == 1 and agent._yuka_exit is None
    assert not agent._yuka_in_query   # the next turn starts a fresh per-turn count
    assert asyncio.run(agent._query_llm(chat=None, prompt="turn 2")) == "reply after 4 calls"   # not capped: no retry
    assert agent._yuka_length_retries == 2 and agent._yuka_turns_with_retries == 1 and agent._yuka_retry_depth == 0


def test_terminus_gives_up_after_max_length_retries_in_one_turn(monkeypatch, tmp_path):
    import json

    from yuka.harbor.agents import LengthRetriesExceeded

    agent, calls = _t2_with_retrying_base(monkeypatch, tmp_path, capped_replies=10, max_length_retries=2)
    with pytest.raises(LengthRetriesExceeded):
        asyncio.run(agent._query_llm(chat=None, prompt="turn 1"))
    assert calls == ["turn 1", "re-issue 1", "re-issue 2"]   # three capped replies, the fourth request is not sent
    assert agent._yuka_length_retries == 3 and agent._yuka_exit == "LengthRetriesExceeded"
    agent._write_exit_report()
    report = json.loads((tmp_path / "agent" / "terminus2.exit.json").read_text())
    assert report == {"exit_status": "LengthRetriesExceeded", "length_retries": 3, "turns_with_retries": 1, "max_length_retries": 2,
                      "turns": 1, "max_turns": None, "step_output_tokens": 0, "max_step_output_tokens": None}


def test_terminus_run_resets_counters_and_writes_the_exit_report(monkeypatch, tmp_path):
    import json

    from harbor.agents.terminus_2.terminus_2 import Terminus2

    async def quiet_run(self, instruction, environment, context):
        self._yuka_length_retries = 5   # pretend the step saw retries
        self._yuka_turns_with_retries = 2

    monkeypatch.setattr(Terminus2, "run", quiet_run)
    agent, _ = _t2_with_retrying_base(monkeypatch, tmp_path, capped_replies=0)
    agent._session = FakeSession(alive=True)
    agent._yuka_length_retries = 99
    asyncio.run(agent.run("step", FakeEnv(), context=None))
    report = json.loads((tmp_path / "agent" / "terminus2.exit.json").read_text())
    assert report["exit_status"] is None and report["length_retries"] == 5 and report["turns_with_retries"] == 2
    assert report["max_length_retries"] == 2   # the default


def test_terminus_option_is_declared_to_harbor_preflight():
    """TSUBAME job 9323815 (2026-11-09): ``harbor run`` validates a cell's kwargs against ``options_model`` before any
    trial; an option known only to the constructor fails there, after the node and the model start-up were paid for."""
    import pytest

    from yuka.harbor.agents import Terminus2KillOnCancel

    kwargs = {"llm_call_kwargs": {"max_tokens": 16384, "extra_body": {"thinking_token_budget": 8192}}, "max_length_retries": 2,
              "max_turns": 60, "max_step_output_tokens": 150000,
              "model_info": {"max_tokens": 131072, "max_input_tokens": 120000, "max_output_tokens": 16384}}
    Terminus2KillOnCancel.preflight(kwargs=kwargs)   # the successor cell's kwargs
    with pytest.raises(ValueError, match="Unknown option 'max_length_retrie'"):
        Terminus2KillOnCancel.preflight(kwargs={**kwargs, "max_length_retrie": 2})
    with pytest.raises(ValueError, match="max_length_retries"):
        Terminus2KillOnCancel.preflight(kwargs={**kwargs, "max_length_retries": -1})
    assert _t2(max_length_retries=1)._yuka_max_length_retries == 1
    assert _t2()._yuka_max_length_retries == 2


# --- the same, against Harbor's real _query_llm (tenacity-wrapped, three attempts per nesting level) ---

class _CappedChat:
    """A Harbor ``Chat`` stand-in whose first ``capped`` replies end with finish_reason=length."""

    def __init__(self, capped: int, tokens_per_reply: int = 100, start_tokens: int = 0):
        self.capped, self.tokens_per_reply = capped, tokens_per_reply
        self.prompts: list[str] = []
        self.messages: list[dict] = []
        self.total_output_tokens = start_tokens

    async def chat(self, prompt, **kwargs):
        from harbor.llms.base import LLMResponse, OutputLengthExceededError

        self.prompts.append(prompt)
        if len(self.prompts) <= self.capped:
            raise OutputLengthExceededError("cut at max_tokens", truncated_response="still thinking")
        self.total_output_tokens += self.tokens_per_reply
        return LLMResponse(content='{"analysis": "a", "plan": "p", "commands": []}')

    def reset_response_chain(self):
        pass


def _t2_real(tmp_path, **kw):
    from yuka.harbor.agents import Terminus2KillOnCancel

    return Terminus2KillOnCancel(logs_dir=tmp_path / "agent", model_name="openai/x", llm_call_kwargs={"max_tokens": 32768},
                                 model_info={"max_tokens": 131072, "max_input_tokens": 120000, "max_output_tokens": 32768,
                                             "input_cost_per_token": 0.0, "output_cost_per_token": 0.0}, **kw)


def test_giving_up_is_not_reissued_by_harbors_retry_wrapper(tmp_path):
    """Harbor wraps ``_query_llm`` in a three-attempt tenacity retry on any ``Exception``, at every nesting level.
    A plain exception from the nested call was re-sent by each level (nine capped replies instead of three, found
    2026-11-10 before the bound ever ran on the cluster); the give-up now travels as a BaseException."""
    from yuka.harbor.agents import LengthRetriesExceeded

    agent = _t2_real(tmp_path, max_length_retries=2)
    chat = _CappedChat(capped=99)
    with pytest.raises(LengthRetriesExceeded):
        asyncio.run(agent._query_llm(chat, "turn 1"))
    assert len(chat.prompts) == 3          # the turn's request and two re-issues, nothing re-sent after giving up
    assert agent._yuka_length_retries == 3 and agent._yuka_exit == "LengthRetriesExceeded" and not agent._yuka_in_query


def test_step_token_budget_ends_the_step_before_the_next_turn(tmp_path):
    """The budget counts this step's output tokens only (the chat may carry earlier steps') and is checked before
    a turn, so a step overshoots by at most one reply."""
    import json

    from yuka.harbor.agents import StepTokenBudgetExceeded

    agent = _t2_real(tmp_path, max_step_output_tokens=250)
    chat = _CappedChat(capped=0, tokens_per_reply=100, start_tokens=5000)

    async def step():
        for turn in range(1, 10):
            await agent._query_llm(chat, f"turn {turn}")

    with pytest.raises(StepTokenBudgetExceeded, match="300 output tokens used in this step after 3 turns"):
        asyncio.run(step())
    assert chat.prompts == ["turn 1", "turn 2", "turn 3"] and agent._yuka_exit == "StepTokenBudgetExceeded"
    agent._write_exit_report()
    report = json.loads((tmp_path / "agent" / "terminus2.exit.json").read_text())
    assert report["turns"] == 3 and report["step_output_tokens"] == 300 and report["max_step_output_tokens"] == 250
    agent._yuka_reset_step_counters()   # the next step of the chain starts from zero on the same chat
    asyncio.run(agent._query_llm(chat, "next step, turn 1"))
    assert agent._yuka_step_tokens == 100 and agent._yuka_turns == 1


def test_a_reply_cut_at_max_tokens_counts_against_the_step_budget(tmp_path):
    """Harbor drops a cut reply before the chat counts it; the wrapper charges the cap (32768 here) for each."""
    from yuka.harbor.agents import StepTokenBudgetExceeded

    agent = _t2_real(tmp_path, max_step_output_tokens=32800)
    chat = _CappedChat(capped=1, tokens_per_reply=100)
    asyncio.run(agent._query_llm(chat, "turn 1"))   # one cut reply, then a normal one
    assert agent._yuka_step_tokens == 32768 + 100 and agent._yuka_length_retries == 1
    with pytest.raises(StepTokenBudgetExceeded):
        asyncio.run(agent._query_llm(chat, "turn 2"))
    assert len(chat.prompts) == 2


def test_summarisation_sub_calls_count_against_the_step_budget(tmp_path):
    """Harbor's context summarisation calls the model outside the chat and counts the tokens in
    ``_subagent_metrics``, zeroed at the start of each ``run``. Uncounted, a prg step reached 200,998 output tokens
    against a budget of 150,000 (2026-11-15)."""
    from harbor.agents.terminus_2.terminus_2 import SubagentMetrics

    from yuka.harbor.agents import StepTokenBudgetExceeded

    agent = _t2_real(tmp_path, max_step_output_tokens=1000)
    chat = _CappedChat(capped=0, tokens_per_reply=100)
    asyncio.run(agent._query_llm(chat, "turn 1"))
    agent._subagent_metrics.total_completion_tokens += 600   # a summarisation between two turns
    asyncio.run(agent._query_llm(chat, "turn 2"))
    assert agent._yuka_step_tokens == 100 + 600 + 100
    agent._subagent_metrics.total_completion_tokens += 300
    with pytest.raises(StepTokenBudgetExceeded, match="1100 output tokens used in this step after 2 turns"):
        asyncio.run(agent._query_llm(chat, "turn 3"))
    agent._yuka_reset_step_counters()               # next step: Yuka's reset, then Harbor's new counter
    agent._subagent_metrics = SubagentMetrics()
    asyncio.run(agent._query_llm(chat, "next step, turn 1"))
    assert agent._yuka_step_tokens == 100
    agent._subagent_metrics.total_completion_tokens += 50
    asyncio.run(agent._query_llm(chat, "next step, turn 2"))
    assert agent._yuka_step_tokens == 250


def test_running_out_of_turns_is_recorded(monkeypatch, tmp_path):
    import json

    from harbor.agents.terminus_2.terminus_2 import Terminus2

    chat = _CappedChat(capped=0)

    async def two_turn_loop(self, instruction, environment, context):   # Harbor's loop ends silently at max_turns
        for turn in range(self.options.max_turns):
            await self._query_llm(chat, f"turn {turn + 1}")

    monkeypatch.setattr(Terminus2, "run", two_turn_loop)
    agent = _t2_real(tmp_path, max_turns=2, suppress_max_turns_warning=True)
    agent._session = FakeSession(alive=True)
    asyncio.run(agent.run("step", FakeEnv(), context=None))
    report = json.loads((tmp_path / "agent" / "terminus2.exit.json").read_text())
    assert report["exit_status"] == "MaxTurnsReached" and report["turns"] == 2 and report["max_turns"] == 2


def test_docker_session_ids_never_join_a_dash_to_an_underscore():
    import re

    from yuka.harbor.envs import docker_safe_session_id

    # Harbor's trial name for jpatch__from-apply__mswea-qwen3.8-27b-fp8-plan-first__c03897e1
    bad = "jpatch__from-apply__mswea-qwen3.__BkiTCWu__env"
    safe = docker_safe_session_id(bad)
    assert safe == "jpatch__from-apply__mswea-qwen3__BkiTCWu__env"
    # what Compose derives from it must be a valid image name component
    assert re.fullmatch(r"[a-z0-9]+((\.|_|__|-+)[a-z0-9]+)*", f"{safe.lower()}-main")
    assert docker_safe_session_id("cronspec__from-schedule__human__7YpJyQL__env") == "cronspec__from-schedule__human__7YpJyQL__env"
    assert docker_safe_session_id("a.-_b") == "a_b"
