"""Self-contained model serving: ``yuka serve``.

Yuka owns the OpenAI-compatible inference server the agents talk to, so a benchmark run
never depends on somebody else's endpoint or credentials:

* backends: **SGLang** (``python -m sglang.launch_server``) or **vLLM**
  (``python -m vllm.entrypoints.openai.api_server``)
* launchers: **native** (a dedicated venv, e.g. the hash-locked SGLang environment in
  ``serving/``) or **apptainer** (``apptainer exec --nv <sif>`` inside an HPC allocation)
* a random API key is generated per profile and kept in a 0600 file; it never appears in
  argv (SGLang reads a config file, vLLM reads ``VLLM_API_KEY``)
* ``start --wait`` blocks until ``/health`` and an authenticated ``/v1/models`` answer, then
  sends one **probe** chat completion with a dummy tool and ``tool_choice: auto`` (what
  mini-swe-agent sends on every step) and fails if the server rejects it, so a misconfigured
  server kills the job before any cell spends GPU time; it writes ``endpoint.json``; ``env`` prints ``export YUKA_BASE_URL=... YUKA_API_KEY=...`` for
  the experiment matrix (``base_url: ${YUKA_BASE_URL}``)

State lives under ``$YUKA_SERVE_DIR`` (default ``~/.yuka/serve/<profile>``):
``pid``, ``api_key``, ``server.log``, ``launch.json`` (redacted argv), ``endpoint.json``.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator

from .util import read_yaml

_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}$]*))?\}")


def expand(value: Any) -> Any:
    """Expand ``${VAR}`` / ``${VAR:-default}`` recursively in strings, lists and dicts."""
    if isinstance(value, str):
        def repl(m: re.Match) -> str:
            return os.environ.get(m.group(1), m.group(2) if m.group(2) is not None else m.group(0))
        # innermost first, so ${A:-${B}/x} resolves ${B} before the outer default is applied
        for _ in range(5):
            new = _VAR.sub(repl, value)
            if new == value:
                break
            value = new
        return os.path.expanduser(value)
    if isinstance(value, list):
        return [expand(v) for v in value]
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    return value


class InstallSpec(BaseModel):
    lock: str | None = Field(default=None, description="pip requirements lock (hash-checked) for the native venv.")
    packages: list[str] = Field(default_factory=list, description="Alternative: packages to install.")
    python: str = "3.12"
    index_url: str | None = None


class ServeProfile(BaseModel):
    name: str
    description: str = ""
    backend: Literal["sglang", "vllm"] = "sglang"
    launcher: Literal["native", "apptainer"] = "native"
    python: str | None = Field(default=None, description="Native launcher: interpreter of the serving venv.")
    sif: str | None = Field(default=None, description="Apptainer launcher: image path or docker:// URI.")
    model_path: str
    served_model_name: str
    revision: str | None = None
    host: str = "127.0.0.1"
    port: int | Literal["auto"] = Field(default=30001, description='TCP port; "auto" (or 0) picks a free one at start. '
                                        'Use "auto" on shared nodes (TSUBAME node_q/gpu_1 share a host with other users\' jobs).')
    advertise_host: str | None = Field(default=None, description="Host clients should use (e.g. the docker0 address).")
    gpus: str | None = Field(default=None, description="CUDA_VISIBLE_DEVICES for the server.")
    tensor_parallel: int = 1
    min_free_mib: int | None = Field(default=None, description="Refuse to start unless this much GPU memory is free.")
    args: dict[str, Any] = Field(default_factory=dict, description="Extra server flags, kebab or snake case; bool True = flag.")
    env: dict[str, str] = Field(default_factory=dict)
    binds: list[str] = Field(default_factory=list, description="Apptainer -B mounts.")
    scratch_dir: str | None = Field(default=None, description="Apptainer launcher: node-local directory whose home/ and tmp/ become the container's /root and /tmp (torch/triton/vLLM caches); default <state dir>/scratch.")
    ready_timeout_sec: int = 900
    probe: Literal["tools", "chat", "none"] = Field(default="tools", description=(
        'Request sent after the server is up: "tools" = chat completion with a dummy tool and tool_choice auto '
        '(required by mini-swe-agent 2.x; vLLM answers 400 without --enable-auto-tool-choice/--tool-call-parser), '
        '"chat" = plain chat completion, "none" = skip.'))
    probe_timeout_sec: int = Field(default=180, description="Budget for the probe (first request may be slow).")
    probe_extra_body: dict[str, Any] | None = Field(default=None, description=(
        "Extra request fields the agents will send (a JSON object, or a JSON string from an environment variable; "
        "empty = none), added to the probe so a server that rejects them fails before any trial. With "
        "thinking_token_budget in it, a second request checks that the budget is enforced, not just accepted."))
    install: InstallSpec = Field(default_factory=InstallSpec)

    @field_validator("probe_extra_body", mode="before")
    @classmethod
    def _parse_probe_extra_body(cls, value: Any) -> Any:
        if isinstance(value, str):
            return json.loads(value) if value.strip() else None
        return value

    @property
    def auto_port(self) -> bool:
        return self.port == "auto" or self.port == 0

    @property
    def base_url(self) -> str:
        """Display form; the effective URL (after ``port: auto`` is resolved) is ``ServeState.base_url()``."""
        return self.base_url_for(0).replace(":0/", ":auto/") if self.auto_port else self.base_url_for(int(self.port))

    def base_url_for(self, port: int) -> str:
        return f"http://{self.advertise_host or self.host}:{port}/v1"

    def local_url_for(self, port: int) -> str:
        host = "127.0.0.1" if self.host in {"0.0.0.0", "::"} else self.host
        return f"http://{host}:{port}"


def load_profile(path_or_name: str | Path, profiles_dir: Path) -> ServeProfile:
    path = Path(path_or_name)
    if not path.exists():
        for ext in (".yaml", ".yml"):
            cand = Path(profiles_dir) / f"{path_or_name}{ext}"
            if cand.exists():
                path = cand
                break
    if not path.exists():
        raise FileNotFoundError(f"serving profile {path_or_name!r} not found in {profiles_dir}")
    data = expand(read_yaml(path) or {})
    data.setdefault("name", path.stem)
    return ServeProfile.model_validate(data)


class ServeState:
    def __init__(self, profile: ServeProfile, root: Path | None = None):
        self.profile = profile
        base = root or Path(os.environ.get("YUKA_SERVE_DIR", Path.home() / ".yuka" / "serve"))
        self.dir = Path(base) / profile.name
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            self.dir.chmod(0o700)
        except OSError:
            pass

    @property
    def pid_file(self) -> Path:
        return self.dir / "pid"

    @property
    def key_file(self) -> Path:
        return self.dir / "api_key"

    @property
    def log_file(self) -> Path:
        return self.dir / "server.log"

    @property
    def endpoint_file(self) -> Path:
        return self.dir / "endpoint.json"

    @property
    def config_file(self) -> Path:
        return self.dir / "server.yaml"

    @property
    def port_file(self) -> Path:
        return self.dir / "port"

    def port(self) -> int:
        """Effective port: the one chosen at start for ``port: auto``, else the profile's."""
        if self.profile.auto_port:
            try:
                return int(self.port_file.read_text().strip())
            except (OSError, ValueError):
                return 0
        return int(self.profile.port)

    def local_url(self) -> str:
        return self.profile.local_url_for(self.port())

    def base_url(self) -> str:
        return self.profile.base_url_for(self.port())

    def api_key(self) -> str:
        if self.key_file.exists():
            return self.key_file.read_text().strip()
        key = "yuka-" + secrets.token_urlsafe(32)
        self.key_file.write_text(key)
        self.key_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
        return key

    def pid(self) -> int | None:
        try:
            return int(self.pid_file.read_text().strip())
        except (OSError, ValueError):
            return None

    proc: subprocess.Popen | None = None

    def running(self) -> bool:
        if self.proc is not None and self.proc.poll() is not None:
            return False  # reaped: exited
        pid = self.pid()
        if pid is None:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return not _is_zombie(pid)


def _is_zombie(pid: int) -> bool:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("State:"):
                return line.split()[1] in {"Z", "X"}
    except OSError:
        return False
    return False


def _flag(name: str) -> str:
    return "--" + name.replace("_", "-")


def _arg_list(args: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for key, value in args.items():
        if value is None or value is False or value == "":   # "" = an unset ${VAR:-} in the profile
            continue
        if value is True:
            out.append(_flag(key))
        elif isinstance(value, dict):
            out.extend([_flag(key), json.dumps(value)])
        elif isinstance(value, list):
            out.extend([_flag(key), *map(str, value)])
        else:
            out.extend([_flag(key), str(value)])
    return out


def build_command(profile: ServeProfile, state: ServeState, api_key: str) -> tuple[list[str], dict[str, str]]:
    """Return (argv, extra_env). The key is never placed in argv."""
    env: dict[str, str] = dict(profile.env)
    if profile.gpus:
        env["CUDA_VISIBLE_DEVICES"] = profile.gpus
    if profile.backend == "sglang":
        cfg: dict[str, Any] = {
            "model-path": profile.model_path, "served-model-name": profile.served_model_name,
            "host": profile.host, "port": state.port(), "api-key": api_key, "tp": profile.tensor_parallel,
        }
        if profile.revision:
            cfg["revision"] = profile.revision
        for k, v in profile.args.items():
            if v is not None and v is not False:
                cfg[k.replace("_", "-")] = v
        state.config_file.write_text(yaml.safe_dump(cfg, sort_keys=False))
        state.config_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
        inner = ["-m", "sglang.launch_server", "--config", str(state.config_file)]
    else:
        env["VLLM_API_KEY"] = api_key
        inner = ["-m", "vllm.entrypoints.openai.api_server", "--model", profile.model_path,
                 "--served-model-name", profile.served_model_name, "--host", profile.host, "--port", str(state.port()),
                 "--tensor-parallel-size", str(profile.tensor_parallel)]
        if profile.revision:
            inner += ["--revision", profile.revision]
        inner += _arg_list(profile.args)
    if profile.launcher == "native":
        python = profile.python or str(default_venv(profile) / "bin" / "python")
        # FlashInfer/Torch JIT need ninja, nvcc wrappers etc. from the serving venv's bin.
        venv_bin = str(Path(python).parent)  # not resolve(): the venv python is a symlink into uv's python dir
        env["PATH"] = venv_bin + os.pathsep + os.environ.get("PATH", "")
        return [python, *inner], env
    if not profile.sif:
        raise ValueError("apptainer launcher needs 'sif'")
    # HPC notes (TSUBAME 4.0): the session tmpfs is capped at 64 MiB, so the server gets a real
    # scratch directory as /root and /tmp instead of --containall/--writable-tmpfs; the host /dev
    # (incl. /dev/shm for tensor parallel) stays bound; settings and the API key travel through
    # APPTAINERENV_* so they never show up in `ps`.
    # A variable left unset (e.g. $T4TMPDIR outside a TSUBAME job) stays as literal "${...}" text: refuse it rather than
    # create a directory of that name or fall back to /tmp (TSUBAME AI-agent policy, docs/tsubame.md).
    unresolved = [s for s in (profile.scratch_dir or "", *profile.binds) if "${" in s]
    if unresolved:
        raise ValueError(f"profile {profile.name!r}: unset variable in {unresolved}; run inside a job that sets it")
    scratch = Path(profile.scratch_dir) if profile.scratch_dir else state.dir / "scratch"
    for sub in ("home", "tmp"):
        (scratch / sub).mkdir(parents=True, exist_ok=True)
    cmd = ["apptainer", "exec", "--nv", "--home", f"{scratch / 'home'}:/root",
           "-B", f"{scratch / 'tmp'}:/tmp", "-B", f"{scratch / 'tmp'}:/var/tmp", "-B", f"{state.dir}:{state.dir}"]
    for b in profile.binds:
        cmd += ["-B", b]
    cmd += [profile.sif, "python3", *inner]
    return cmd, {f"APPTAINERENV_{k}": v for k, v in env.items()}


def default_venv(profile: ServeProfile) -> Path:
    return Path(os.environ.get("YUKA_SERVE_DIR", Path.home() / ".yuka" / "serve")) / f"venv-{profile.backend}"


def install(profile: ServeProfile, repo_root: Path, *, force: bool = False) -> Path:
    """Create the native serving venv from the profile's lock or package list (uses uv)."""
    venv = Path(profile.python).parent.parent if profile.python else default_venv(profile)
    py = venv / "bin" / "python"
    if py.exists() and not force:
        print(f"serving venv present: {venv}")
        return py
    spec = profile.install
    subprocess.run(["uv", "venv", "--python", spec.python, str(venv)], check=True)
    if spec.lock:
        lock = Path(spec.lock)
        if not lock.is_absolute():
            lock = repo_root / lock
        cmd = ["uv", "pip", "sync", "--python", str(py), "--require-hashes", str(lock)]
    elif spec.packages:
        cmd = ["uv", "pip", "install", "--python", str(py), *spec.packages]
    else:
        cmd = ["uv", "pip", "install", "--python", str(py), "sglang[all]" if profile.backend == "sglang" else "vllm"]
    if spec.index_url:
        cmd += ["--index-url", spec.index_url]
    subprocess.run(cmd, check=True)
    return py


def port_in_use(host: str, port: int) -> bool:
    """True when something already accepts connections on host:port (another user's server, a stale one of ours)."""
    try:
        with socket.create_connection(("127.0.0.1" if host in {"0.0.0.0", "::"} else host, port), timeout=1.0):
            return True
    except OSError:
        return False


def pick_free_port(host: str) -> int:
    bind_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((bind_host, 0))
        return int(s.getsockname()[1])


def gpu_free_mib(gpu: str | None = None) -> list[int] | None:
    cmd = ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"]
    if gpu:
        cmd.insert(1, f"--id={gpu.split(',')[0]}")
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_free_mib(out)


def parse_free_mib(text: str) -> list[int]:
    return [int(float(line.strip())) for line in text.splitlines() if line.strip()]


def preflight(profile: ServeProfile) -> list[str]:
    problems: list[str] = []
    if profile.launcher == "native":
        python = profile.python or str(default_venv(profile) / "bin" / "python")
        if not Path(python).exists():
            problems.append(f"serving interpreter missing: {python} (run `yuka serve install`)")
    else:
        if shutil.which("apptainer") is None:
            problems.append("apptainer not on PATH")
        if profile.sif and not profile.sif.startswith(("docker://", "oras://")) and not Path(profile.sif).exists():
            problems.append(f"SIF missing: {profile.sif}")
    if not profile.model_path.startswith(("hf://",)) and "/" in profile.model_path and Path(profile.model_path).is_absolute():
        if not Path(profile.model_path).exists():
            problems.append(f"model path missing: {profile.model_path}")
    if not profile.auto_port and port_in_use(profile.host, int(profile.port)):
        problems.append(f"port {profile.port} on {profile.host} is already in use (another job's server? use port: auto on shared nodes)")
    if profile.min_free_mib:
        free = gpu_free_mib(profile.gpus)
        if free is None:
            problems.append("nvidia-smi not available; cannot check free GPU memory")
        elif min(free) < profile.min_free_mib:
            problems.append(f"GPU has {min(free)} MiB free, profile needs {profile.min_free_mib} MiB "
                            "(another server is probably holding the GPU; Yuka never stops other processes)")
    return problems


def start(profile: ServeProfile, state: ServeState, *, wait: bool, skip_preflight: bool = False) -> dict[str, Any]:
    if state.running():
        return {"status": "already-running", "pid": state.pid(), **_endpoint(profile, state)}
    if not skip_preflight:
        problems = preflight(profile)
        if problems:
            raise RuntimeError("preflight failed:\n  - " + "\n  - ".join(problems))
    key = state.api_key()
    if profile.auto_port:
        state.port_file.write_text(str(pick_free_port(profile.host)))
    argv, extra_env = build_command(profile, state, key)
    env = {**os.environ, **extra_env}
    if profile.backend == "vllm" and "VLLM_PORT" in env and not str(env["VLLM_PORT"]).isdigit():
        # vllm/envs.py parses $VLLM_PORT as an integer distributed port; keep Yuka's "auto" out of the child env.
        env.pop("VLLM_PORT", None)
    log = open(state.log_file, "ab")
    proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True, cwd=state.dir)
    state.proc = proc
    state.pid_file.write_text(str(proc.pid))
    redacted = [a if a != key else "<redacted>" for a in argv]
    (state.dir / "launch.json").write_text(json.dumps({
        "argv": redacted, "env_keys": sorted(extra_env), "profile": profile.model_dump(), "started_at": time.time()}, indent=2, default=str))
    info: dict[str, Any] = {"status": "started", "pid": proc.pid, "log": str(state.log_file)}
    if wait:
        info.update(ready(profile, state))
    return info


def _get(url: str, key: str | None = None, timeout: float = 5.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode(errors="replace")[:2000]
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0, ""


def _post_json(url: str, payload: dict[str, Any], key: str | None = None, timeout: float = 60.0) -> tuple[int, str]:
    """POST JSON; returns (status, body). status 0 = no HTTP answer (connection refused/timeout)."""
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode(errors="replace")[:4000]
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode(errors="replace")[:4000]
        except OSError:
            body = ""
        return exc.code, body
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0, ""


PROBE_TOOL = {"type": "function", "function": {
    "name": "yuka_probe", "description": "Health probe; call it with text='ok'.",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}


def probe_request(profile: ServeProfile, mode: str) -> dict[str, Any]:
    """The request body of the readiness probe (what the agents will send, minus the real task)."""
    body: dict[str, Any] = {"model": profile.served_model_name, "max_tokens": 64, "temperature": 0,
                            "messages": [{"role": "user", "content": "Reply with the single word ok."}]}
    if mode == "tools":
        body["tools"] = [PROBE_TOOL]
        body["tool_choice"] = "auto"
    body.update(profile.probe_extra_body or {})
    return body


THINKING_PROBE_BUDGET = 64
THINKING_PROBE_MAX_TOKENS = 512


def thinking_budget_probe_request(profile: ServeProfile) -> dict[str, Any]:
    """A request that invites long reasoning under a tiny thinking budget: with the budget enforced the server
    closes the reasoning after ``THINKING_PROBE_BUDGET`` tokens and the answer starts well inside ``max_tokens``."""
    return {"model": profile.served_model_name, "max_tokens": THINKING_PROBE_MAX_TOKENS, "temperature": 0,
            "thinking_token_budget": THINKING_PROBE_BUDGET,
            "messages": [{"role": "user", "content": "Design an interval tree with insert, delete and stabbing queries. "
                                                     "Think it through in depth before answering, then answer in one sentence."}]}


def thinking_budget_probe(profile: ServeProfile, state: ServeState, timeout: float) -> dict[str, Any]:
    """Check that ``thinking_token_budget`` is enforced. vLLM accepts the field whenever a reasoning parser is set,
    but the budget only bites if the parser's start/end strings tokenize and the template's open ``<think>`` is
    seen; a run that relies on it and silently lacks it is as clock-bound as the ones it replaces."""
    code, body = _post_json(f"{state.local_url()}/v1/chat/completions", thinking_budget_probe_request(profile), state.api_key(), timeout=timeout)
    if code != 200:
        raise RuntimeError(f"server answered HTTP {code or 'timeout'} to the thinking-budget probe: {_error_message(body)}")
    try:
        choice = json.loads(body)["choices"][0]
        msg = choice.get("message") or {}
    except (json.JSONDecodeError, KeyError, IndexError, TypeError, AttributeError):
        raise RuntimeError(f"thinking-budget probe got HTTP 200 but no choices in the answer: {body[:300]}")
    reasoning = msg.get("reasoning") or msg.get("reasoning_content") or ""
    content = msg.get("content") or ""
    info = {"budget": THINKING_PROBE_BUDGET, "finish_reason": choice.get("finish_reason"),
            "reasoning_chars": len(reasoning), "content_chars": len(content)}
    if not content.strip() and choice.get("finish_reason") == "length":
        raise RuntimeError(f"thinking_token_budget={THINKING_PROBE_BUDGET} was accepted but not enforced: after "
                           f"{THINKING_PROBE_MAX_TOKENS} tokens the reply was still reasoning ({len(reasoning)} chars, no answer). "
                           f"Check --reasoning-parser / --reasoning-config in the serving profile; see {state.log_file}")
    return info


def _error_message(body: str) -> str:
    try:
        err = json.loads(body).get("error", body)
        return err.get("message", str(err)) if isinstance(err, dict) else str(err)
    except (json.JSONDecodeError, AttributeError):
        return body.strip()[:300]


def probe(profile: ServeProfile, state: ServeState, mode: str | None = None) -> dict[str, Any]:
    """Send one chat completion shaped like an agent request and fail on anything but a normal answer.

    This catches server configurations that pass /health and /v1/models but reject what the scaffolds
    send: on TSUBAME (2026-10-29) a vLLM profile without ``--enable-auto-tool-choice`` answered 400 to
    mini-swe-agent's first step in every cell, and the whole pass scored 0 while looking healthy.
    Connection errors and timeouts are retried until ``probe_timeout_sec``; HTTP errors fail at once.
    """
    mode = mode or profile.probe
    if mode == "none":
        return {"mode": "none"}
    key = state.api_key()
    url = f"{state.local_url()}/v1/chat/completions"
    payload = probe_request(profile, mode)
    deadline = time.time() + profile.probe_timeout_sec
    t0 = time.time()
    while True:
        code, body = _post_json(url, payload, key, timeout=max(5.0, deadline - time.time()))
        if code == 200:
            try:
                msg = json.loads(body)["choices"][0]
            except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                raise RuntimeError(f"probe ({mode}) got HTTP 200 but no choices in the answer: {body[:300]}")
            calls = (msg.get("message") or {}).get("tool_calls") or []
            info = {"mode": mode, "finish_reason": msg.get("finish_reason"), "tool_calls": len(calls),
                    "latency_s": round(time.time() - t0, 1)}
            extra = profile.probe_extra_body or {}
            if extra:
                info["extra_body"] = extra
            if "thinking_token_budget" in extra:
                info["thinking_budget"] = thinking_budget_probe(profile, state, timeout=max(30.0, deadline - time.time()))
            return info
        if code != 0:
            what = "tool calling" if mode == "tools" else "chat completions"
            raise RuntimeError(f"server answered HTTP {code} to the {what} probe: {_error_message(body)}\n"
                               f"Every agent step would fail the same way; fix the serving profile "
                               f"(vLLM: enable-auto-tool-choice + tool-call-parser) before spending GPU time.")
        if time.time() >= deadline:
            raise TimeoutError(f"probe ({mode}) got no answer within {profile.probe_timeout_sec}s; see {state.log_file}")
        time.sleep(5)


def ready(profile: ServeProfile, state: ServeState) -> dict[str, Any]:
    key = state.api_key()
    deadline = time.time() + profile.ready_timeout_sec
    while time.time() < deadline:
        if not state.running():
            tail = logs(state, 40)
            state.pid_file.unlink(missing_ok=True)
            raise RuntimeError(f"server process exited; last log lines:\n{tail}")
        code, _ = _get(f"{state.local_url()}/health")
        if code == 200:
            code2, body = _get(f"{state.local_url()}/v1/models", key)
            if code2 == 200:
                models = [m.get("id") for m in json.loads(body).get("data", [])] if body.startswith("{") else []
                if profile.served_model_name not in models:
                    # Seen on TSUBAME node_q (2026-10-29): port 8000 belonged to another user's vLLM on the
                    # shared node; our server died on bind while the foreign one answered the health check.
                    raise RuntimeError(f"{state.local_url()} is served by a foreign process (models {models}); "
                                       f"expected {profile.served_model_name}. Use port: auto or another port.")
                info = _endpoint(profile, state, models=models)
                info["probe"] = probe(profile, state)
                state.endpoint_file.write_text(json.dumps(info, indent=2))
                return {"status": "ready", **info}
            if code2 in (401, 403):
                raise RuntimeError("server rejects Yuka's API key: stale state dir or a foreign server on this port")
        time.sleep(5)
    raise TimeoutError(f"server not ready after {profile.ready_timeout_sec}s; see {state.log_file}")


def _endpoint(profile: ServeProfile, state: ServeState, models: list[str] | None = None) -> dict[str, Any]:
    return {"base_url": state.base_url(), "local_url": state.local_url() + "/v1", "served_model_name": profile.served_model_name,
            "harbor_model": f"openai/{profile.served_model_name}", "api_key_file": str(state.key_file),
            "pid": state.pid(), "models": models or []}


def status(profile: ServeProfile, state: ServeState) -> dict[str, Any]:
    info: dict[str, Any] = {"profile": profile.name, "running": state.running(), "pid": state.pid(), "state_dir": str(state.dir)}
    if state.running():
        code, _ = _get(f"{state.local_url()}/health")
        info["healthy"] = code == 200
        info.update(_endpoint(profile, state))
    return info


def stop(state: ServeState, *, timeout: float = 60.0) -> str:
    pid = state.pid()
    if pid is None or not state.running():
        state.pid_file.unlink(missing_ok=True)
        return "not running"
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        os.kill(pid, signal.SIGTERM)
    deadline = time.time() + timeout
    while time.time() < deadline and state.running():
        time.sleep(1)
    if state.running():
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        result = "killed"
    else:
        result = "stopped"
    state.pid_file.unlink(missing_ok=True)
    state.endpoint_file.unlink(missing_ok=True)
    state.port_file.unlink(missing_ok=True)
    return result


def env_exports(profile: ServeProfile, state: ServeState) -> str:
    key = state.api_key()
    lines = [f"export YUKA_BASE_URL={shlex.quote(state.base_url())}", f"export YUKA_API_KEY={shlex.quote(key)}",
             f"export OPENAI_API_KEY={shlex.quote(key)}", f"export YUKA_MODEL={shlex.quote('openai/' + profile.served_model_name)}"]
    return "\n".join(lines) + "\n"


def _tail(path: Path, n: int) -> str:
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n:])


def logs(state: ServeState, n: int = 60) -> str:
    key = state.api_key() if state.key_file.exists() else None
    text = _tail(state.log_file, n)
    return text.replace(key, "<redacted>") if key else text
