import os
from pathlib import Path

import pytest
import yaml

from yuka import serving as S

REPO = Path(__file__).resolve().parents[1]
PROFILES = REPO / "configs" / "serving"


def test_expand_env_defaults(monkeypatch):
    monkeypatch.delenv("YUKA_X", raising=False)
    assert S.expand("${YUKA_X:-abc}/m") == "abc/m"
    monkeypatch.setenv("YUKA_X", "v")
    assert S.expand({"a": ["${YUKA_X}", "${NOPE_UNSET}"]}) == {"a": ["v", "${NOPE_UNSET}"]}
    monkeypatch.setenv("SIF_DIR", "/gs/sif")
    monkeypatch.delenv("VLLM_SIF", raising=False)
    assert S.expand("${VLLM_SIF:-${SIF_DIR}/vllm-openai.sif}") == "/gs/sif/vllm-openai.sif"


def test_sglang_native_command_keeps_key_out_of_argv(tmp_path, monkeypatch):
    monkeypatch.setenv("YUKA_SGLANG_PYTHON", "/opt/venv/bin/python")
    prof = S.load_profile("prg-rtx5090-sglang", PROFILES)
    assert prof.backend == "sglang" and prof.base_url == "http://127.0.0.1:30002/v1"
    state = S.ServeState(prof, root=tmp_path)
    key = state.api_key()
    assert key.startswith("yuka-") and oct(state.key_file.stat().st_mode)[-3:] == "600"
    assert state.api_key() == key  # stable
    argv, env = S.build_command(prof, state, key)
    assert argv[:3] == ["/opt/venv/bin/python", "-m", "sglang.launch_server"]
    assert key not in " ".join(argv)
    cfg = yaml.safe_load(state.config_file.read_text())
    assert cfg["api-key"] == key and cfg["tool-call-parser"] == "qwen3_coder" and cfg["port"] == 30002
    assert cfg["mem-fraction-static"] == 0.85 and cfg["trust-remote-code"] is True
    assert env["CUDA_VISIBLE_DEVICES"] == "0" and env["MAX_JOBS"] == "1"
    assert env["PATH"].startswith("/opt/venv/bin" + os.pathsep)


def test_vllm_apptainer_command(tmp_path, monkeypatch):
    for k, v in {"T4TMPDIR": str(tmp_path / "t4"), "SIF_DIR": "/gs/sif", "HF_HOME": "/gs/hf", "MODELS_DIR": "/gs/models", "VLLM_TP": "4", "VLLM_PORT": "8000",
                 "VLLM_MODEL": "/gs/models/Qwen3.8-27B-FP8", "VLLM_SERVED_NAME": "Qwen/Qwen3.8-27B-FP8",
                 "YUKA_SERVE_SCRATCH": str(tmp_path / "scratch")}.items():
        monkeypatch.setenv(k, v)
    prof = S.load_profile("tsubame-vllm", PROFILES)
    state = S.ServeState(prof, root=tmp_path)
    argv, env = S.build_command(prof, state, "k123")
    assert argv[:4] == ["apptainer", "exec", "--nv", "--home"]
    assert argv[4] == f"{tmp_path / 'scratch' / 'home'}:/root" and (tmp_path / "scratch" / "tmp").is_dir()
    assert f"{tmp_path / 'scratch' / 'tmp'}:/tmp" in argv
    assert "/gs/sif/vllm-openai.sif" in argv and "--env" not in argv and "k123" not in " ".join(argv)
    assert "-B" in argv and "/gs/hf:/root/.cache/huggingface" in argv
    i = argv.index("--tensor-parallel-size")
    assert argv[i + 1] == "4" and "--reasoning-parser" in argv and "--max-model-len" in argv
    # mini-swe-agent 2.x uses function calling; without these two flags vLLM answers 400 on every step.
    assert "--enable-auto-tool-choice" in argv and argv[argv.index("--tool-call-parser") + 1] == "qwen3_coder"
    assert argv[argv.index("--model") + 1] == "/gs/models/Qwen3.8-27B-FP8" and "/gs/models:/gs/models" in argv
    assert env["APPTAINERENV_VLLM_API_KEY"] == "k123" and env["APPTAINERENV_HF_HOME"] == "/root/.cache/huggingface"
    assert prof.base_url == "http://127.0.0.1:8000/v1"
    assert f"{tmp_path / 't4'}:{tmp_path / 't4'}" in argv

    # outside a job ($T4TMPDIR or $YUKA_SERVE_SCRATCH unset) the launcher refuses instead of using /tmp or a literal "${...}" path
    for var in ("T4TMPDIR", "YUKA_SERVE_SCRATCH"):
        with monkeypatch.context() as m:
            m.delenv(var)
            bad = S.load_profile("tsubame-vllm", PROFILES)
            with pytest.raises(ValueError, match="unset variable"):
                S.build_command(bad, S.ServeState(bad, root=tmp_path / var), "k")


def test_env_exports_and_status(tmp_path, monkeypatch):
    monkeypatch.setenv("YUKA_SGLANG_PYTHON", str(tmp_path / "nope" / "python"))
    prof = S.load_profile("prg-rtx5090-sglang", PROFILES)
    state = S.ServeState(prof, root=tmp_path)
    text = S.env_exports(prof, state)
    assert "export YUKA_BASE_URL=http://127.0.0.1:30002/v1" in text
    assert "export YUKA_MODEL=openai/RadixArk/Qwen3.8-27B-NVFP4" in text
    assert "export YUKA_API_KEY=yuka-" in text
    st = S.status(prof, state)
    assert st["running"] is False
    problems = S.preflight(prof)
    assert any("interpreter missing" in p for p in problems)
    assert S.stop(state) == "not running"


def test_parse_free_mib():
    assert S.parse_free_mib("31915\n 700 \n") == [31915, 700]


def test_matrix_uses_served_endpoint(monkeypatch):
    from yuka.matrix import expand, load_experiment

    monkeypatch.setenv("YUKA_BASE_URL", "http://10.0.0.1:1234/v1")
    monkeypatch.setenv("YUKA_MODEL", "openai/served-model")
    spec = load_experiment(REPO / "configs" / "experiments" / "prg-sglang-smoke.yaml")
    cell = expand(spec, REPO)[0]
    agent = cell.config["agents"][0]
    assert agent["model_name"] == "openai/served-model" and agent["base_url"] == "http://10.0.0.1:1234/v1"
    monkeypatch.delenv("YUKA_BASE_URL")
    monkeypatch.delenv("YUKA_MODEL")
    spec = load_experiment(REPO / "configs" / "experiments" / "prg-sglang-smoke.yaml")
    assert expand(spec, REPO)[0].config["agents"][0]["base_url"] == "http://127.0.0.1:30002/v1"
    assert os.environ.get("YUKA_MODEL") is None


def test_auto_port_and_foreign_server_detection(tmp_path, monkeypatch):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    for k, v in {"T4TMPDIR": str(tmp_path / "t4"), "SIF_DIR": "/gs/sif", "HF_HOME": "/gs/hf", "MODELS_DIR": "/gs/models", "VLLM_MODEL": "/gs/models/m",
                 "VLLM_SERVED_NAME": "Qwen/Qwen3.8-27B-FP8", "VLLM_PORT": "auto", "YUKA_SERVE_SCRATCH": str(tmp_path / "s")}.items():
        monkeypatch.setenv(k, v)
    prof = S.load_profile("tsubame-vllm", PROFILES)
    assert prof.auto_port
    state = S.ServeState(prof, root=tmp_path)
    port = S.pick_free_port(prof.host)
    state.port_file.write_text(str(port))
    argv, _ = S.build_command(prof, state, "k")
    assert argv[argv.index("--port") + 1] == str(port) and state.base_url().endswith(f":{port}/v1")
    assert f"YUKA_BASE_URL=http://127.0.0.1:{port}/v1" in S.env_exports(prof, state) and prof.base_url.endswith(":auto/v1")

    # a foreign OpenAI server on the port must not count as ready
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"{}" if self.path == "/health" else json.dumps({"data": [{"id": "someone/else"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state.port_file.write_text(str(srv.server_port))
    monkeypatch.setattr(S.ServeState, "running", lambda self: True)
    try:
        with pytest.raises(RuntimeError, match="foreign process"):
            S.ready(prof, state)
        assert S.port_in_use("127.0.0.1", srv.server_port)
    finally:
        srv.shutdown()


def _fake_server(models, on_chat):
    """OpenAI-shaped fake: GET /health, GET /v1/models, POST /v1/chat/completions -> on_chat(payload, headers)."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    seen: list[dict] = []

    class H(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(200, {} if self.path == "/health" else {"data": [{"id": m} for m in models]})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append({"path": self.path, "payload": payload, "auth": self.headers.get("Authorization")})
            self._send(*on_chat(payload))

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


def _tsubame_state(tmp_path, monkeypatch, port):
    for k, v in {"T4TMPDIR": str(tmp_path / "t4"), "SIF_DIR": "/gs/sif", "HF_HOME": "/gs/hf", "MODELS_DIR": "/gs/models", "VLLM_MODEL": "/gs/models/m",
                 "VLLM_SERVED_NAME": "Qwen/Qwen3.8-27B-FP8", "VLLM_PORT": "auto", "YUKA_SERVE_SCRATCH": str(tmp_path / "s")}.items():
        monkeypatch.setenv(k, v)
    prof = S.load_profile("tsubame-vllm", PROFILES)
    prof.probe_timeout_sec = 10
    state = S.ServeState(prof, root=tmp_path)
    state.port_file.write_text(str(port))
    monkeypatch.setattr(S.ServeState, "running", lambda self: True)
    return prof, state


def test_ready_fails_when_server_rejects_tool_calls(tmp_path, monkeypatch):
    # The TSUBAME 2026-10-29 failure: health + identity fine, every agent step 400.
    vllm_400 = {"error": {"message": '"auto" tool choice requires --enable-auto-tool-choice and --tool-call-parser to be set',
                          "type": "BadRequestError", "code": 400}}
    srv, seen = _fake_server(["Qwen/Qwen3.8-27B-FP8"], lambda payload: (400, vllm_400))
    prof, state = _tsubame_state(tmp_path, monkeypatch, srv.server_port)
    try:
        with pytest.raises(RuntimeError, match="HTTP 400 to the tool calling probe: .*enable-auto-tool-choice"):
            S.ready(prof, state)
    finally:
        srv.shutdown()
    assert not state.endpoint_file.exists(), "a rejected probe must not publish the endpoint"
    req = seen[0]
    assert req["path"] == "/v1/chat/completions" and req["auth"] == f"Bearer {state.api_key()}"
    assert req["payload"]["tool_choice"] == "auto" and req["payload"]["tools"][0]["function"]["name"] == "yuka_probe"
    assert req["payload"]["model"] == "Qwen/Qwen3.8-27B-FP8" and req["payload"]["max_tokens"] <= 64


def test_ready_records_probe_and_can_skip_it(tmp_path, monkeypatch):
    import json

    answer = {"choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "yuka_probe", "arguments": '{"text": "ok"}'}}]}}]}
    srv, seen = _fake_server(["Qwen/Qwen3.8-27B-FP8"], lambda payload: (200, answer))
    prof, state = _tsubame_state(tmp_path, monkeypatch, srv.server_port)
    try:
        info = S.ready(prof, state)
        assert info["status"] == "ready" and info["probe"]["mode"] == "tools" and info["probe"]["tool_calls"] == 1
        assert json.loads(state.endpoint_file.read_text())["probe"]["finish_reason"] == "tool_calls"
        assert S.probe(prof, state, "chat")["mode"] == "chat" and "tools" not in seen[-1]["payload"]
        prof.probe = "none"
        assert S.probe(prof, state) == {"mode": "none"} and len(seen) == 2
    finally:
        srv.shutdown()


def test_probe_times_out_without_a_server(tmp_path, monkeypatch):
    prof, state = _tsubame_state(tmp_path, monkeypatch, S.pick_free_port("127.0.0.1"))
    prof.probe_timeout_sec = 1
    with pytest.raises(TimeoutError, match="probe"):
        S.probe(prof, state)


def test_matrix_preflights_agent_kwargs_with_harbor():
    """``yuka matrix`` runs Harbor's option-schema check on every generated cell, so a bad kwarg fails on the laptop
    rather than seven minutes into a cluster job (TSUBAME job 9323815, 2026-11-09)."""
    import pytest

    from yuka.matrix import expand, load_experiment, preflight_cells

    cells = expand(load_experiment(REPO / "configs" / "experiments" / "tsubame-succ.yaml"), REPO)
    preflight_cells(cells)
    t2 = next(c for c in cells if "terminus2" in c.job_name)
    assert t2.config["agents"][0]["kwargs"]["max_length_retries"] == 2
    t2.config["agents"][0]["kwargs"]["no_such_option"] = 1
    with pytest.raises(ValueError, match=rf"cell {t2.job_name}: .*\n.*Unknown option 'no_such_option'"):
        preflight_cells(cells)


def test_vllm_profile_passes_template_defaults_and_probe_fields_from_the_model_env(tmp_path, monkeypatch):
    """qwen3.8-27b-fp8-rmed.env: reasoning effort as a server-side template default, the thinking budget in the probe."""
    import json

    monkeypatch.setenv("VLLM_CHAT_TEMPLATE_KWARGS", '{"reasoning_effort": "medium"}')
    monkeypatch.setenv("VLLM_PROBE_EXTRA_BODY", '{"thinking_token_budget": 8192}')
    prof, state = _tsubame_state(tmp_path, monkeypatch, 8000)
    argv, _ = S.build_command(prof, state, "key")
    i = argv.index("--default-chat-template-kwargs")
    assert json.loads(argv[i + 1]) == {"reasoning_effort": "medium"}
    assert prof.probe_extra_body == {"thinking_token_budget": 8192}
    assert S.probe_request(prof, "tools")["thinking_token_budget"] == 8192
    monkeypatch.delenv("VLLM_CHAT_TEMPLATE_KWARGS")
    monkeypatch.delenv("VLLM_PROBE_EXTRA_BODY")
    prof, state = _tsubame_state(tmp_path, monkeypatch, 8000)   # the plain model env: neither flag nor field
    assert "--default-chat-template-kwargs" not in S.build_command(prof, state, "key")[0]
    assert prof.probe_extra_body is None and "thinking_token_budget" not in S.probe_request(prof, "tools")
    assert S._arg_list({"default-chat-template-kwargs": {"enable_thinking": False}}) == ["--default-chat-template-kwargs", '{"enable_thinking": false}']


def test_probe_checks_that_the_thinking_budget_is_enforced(tmp_path, monkeypatch):
    """Accepted is not enforced: with the budget ignored, a reply to the budget probe is still reasoning at max_tokens."""
    monkeypatch.setenv("VLLM_PROBE_EXTRA_BODY", '{"thinking_token_budget": 8192}')
    tool_answer = {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]}
    enforced = {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "reasoning": "x" * 200, "content": "A balanced BST keyed on low endpoints."}}]}
    ignored = {"choices": [{"finish_reason": "length", "message": {"role": "assistant", "reasoning": "x" * 2000, "content": None}}]}

    def server(budget_answer):
        return _fake_server(["Qwen/Qwen3.8-27B-FP8"], lambda payload: (200, budget_answer if payload.get("thinking_token_budget") == S.THINKING_PROBE_BUDGET else tool_answer))

    srv, seen = server(enforced)
    prof, state = _tsubame_state(tmp_path, monkeypatch, srv.server_port)
    try:
        info = S.probe(prof, state)
    finally:
        srv.shutdown()
    assert info["extra_body"] == {"thinking_token_budget": 8192}
    assert info["thinking_budget"] == {"budget": 64, "finish_reason": "stop", "reasoning_chars": 200, "content_chars": 38}
    assert seen[0]["payload"]["thinking_token_budget"] == 8192 and "tools" in seen[0]["payload"]
    assert seen[1]["payload"]["thinking_token_budget"] == 64 and "tools" not in seen[1]["payload"]

    srv, _ = server(ignored)
    prof, state = _tsubame_state(tmp_path, monkeypatch, srv.server_port)
    try:
        with pytest.raises(RuntimeError, match="accepted but not enforced"):
            S.probe(prof, state)
    finally:
        srv.shutdown()

    srv, _ = _fake_server(["Qwen/Qwen3.8-27B-FP8"], lambda payload: (400, {"error": {"message": "thinking_token_budget is set but reasoning_config is not configured."}}))
    prof, state = _tsubame_state(tmp_path, monkeypatch, srv.server_port)
    try:
        with pytest.raises(RuntimeError, match="HTTP 400 .*reasoning_config is not configured"):
            S.probe(prof, state)
    finally:
        srv.shutdown()


def test_start_strips_non_integer_vllm_port_and_supports_inkling_and_muse_envs(tmp_path, monkeypatch):
    """Regression check for TSUBAME jobs 9618209/9618210 (`VLLM_PORT=auto`) + Inkling-2-Mini / Muse-Glimmer-30B flags."""
    captured_env: dict[str, str] = {}

    class DummyProc:
        pid = 42424

        def poll(self):
            return None

    def fake_popen(argv, stdout, stderr, env, start_new_session, cwd):
        captured_env.update(env)
        return DummyProc()

    monkeypatch.setattr(S.subprocess, "Popen", fake_popen)
    prof, state = _tsubame_state(tmp_path, monkeypatch, 8000)
    monkeypatch.setattr(S.ServeState, "running", lambda self: False)
    S.start(prof, state, wait=False, skip_preflight=True)
    assert "VLLM_PORT" not in captured_env

    # Inkling-2-Mini env flags
    for k, v in {
        "VLLM_SIF": "/gs/sif/vllm-openai-inkling-2-mini.sif",
        "VLLM_MODEL": "/gs/models/Inkling-2-Mini",
        "VLLM_SERVED_NAME": "thinkingmachines/Inkling-2-Mini",
        "VLLM_REASONING_PARSER": "inkling",
        "VLLM_TOOL_PARSER": "inkling",
        "VLLM_CHAT_TEMPLATE_KWARGS": '{"reasoning_effort": "medium"}',
    }.items():
        monkeypatch.setenv(k, v)
    ink_prof = S.load_profile("tsubame-vllm", PROFILES)
    ink_argv, _ = S.build_command(ink_prof, S.ServeState(ink_prof, root=tmp_path), "k")
    assert "/gs/sif/vllm-openai-inkling-2-mini.sif" in ink_argv
    assert ink_argv[ink_argv.index("--reasoning-parser") + 1] == "inkling"
    assert ink_argv[ink_argv.index("--tool-call-parser") + 1] == "inkling"
    assert "--generation-config" not in ink_argv

    # Muse-Glimmer-30B-FP8 env flags
    for k, v in {
        "VLLM_SIF": "/gs/sif/vllm-openai-v0.32.0.sif",
        "VLLM_MODEL": "/gs/models/Muse-Glimmer-30B-FP8-block",
        "VLLM_SERVED_NAME": "RedHatAI/Muse-Glimmer-30B-FP8-block",
        "VLLM_GENERATION_CONFIG": "auto",
        "VLLM_REASONING_PARSER": "muse_glimmer",
        "VLLM_TOOL_PARSER": "muse_glimmer",
        "VLLM_LIMIT_MM_PER_PROMPT": '{"image": 0}',
    }.items():
        monkeypatch.setenv(k, v)
    muse_prof = S.load_profile("tsubame-vllm", PROFILES)
    muse_argv, _ = S.build_command(muse_prof, S.ServeState(muse_prof, root=tmp_path), "k")
    assert muse_argv[muse_argv.index("--generation-config") + 1] == "auto"
    assert muse_argv[muse_argv.index("--reasoning-parser") + 1] == "muse_glimmer"
    assert muse_argv[muse_argv.index("--tool-call-parser") + 1] == "muse_glimmer"
    assert muse_argv[muse_argv.index("--limit-mm-per-prompt") + 1] == '{"image": 0}'
