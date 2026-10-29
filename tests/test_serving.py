import os
from pathlib import Path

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
    for k, v in {"SIF_DIR": "/gs/sif", "HF_HOME": "/gs/hf", "MODELS_DIR": "/gs/models", "VLLM_TP": "4"}.items():
        monkeypatch.setenv(k, v)
    prof = S.load_profile("tsubame-node-f-vllm", PROFILES)
    state = S.ServeState(prof, root=tmp_path)
    argv, env = S.build_command(prof, state, "k123")
    assert argv[:4] == ["apptainer", "exec", "--nv", "--containall"]
    assert "/gs/sif/vllm-openai.sif" in argv and "--env" in argv and "VLLM_API_KEY=k123" in argv
    assert "-B" in argv and "/gs/hf:/root/.cache/huggingface" in argv
    i = argv.index("--tensor-parallel-size")
    assert argv[i + 1] == "4" and "--enable-auto-tool-choice" in argv and "--max-model-len" in argv
    assert env == {}
    assert prof.base_url == "http://127.0.0.1:8000/v1"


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
