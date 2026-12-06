"""``yuka`` command line."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import typer
from rich import print as rprint
from rich.table import Table

from . import __version__
from .util import find_repo_root, read_json

app = typer.Typer(help="Yuka: benchmark ways of using coding agents (Harbor-based).", no_args_is_help=True)
tasks_app = typer.Typer(help="Task-set utilities.", no_args_is_help=True)
images_app = typer.Typer(help="Build Docker images and SIF files for the task sets.", no_args_is_help=True)
handoff_app = typer.Typer(help="Cross-agent hand-off (derived task) compiler.", no_args_is_help=True)
tsubame_app = typer.Typer(help="TSUBAME 4.0 job planning.", no_args_is_help=True)
serve_app = typer.Typer(help="Run Yuka's own OpenAI-compatible model server (SGLang/vLLM).", no_args_is_help=True)
app.add_typer(tasks_app, name="tasks")
app.add_typer(images_app, name="images")
app.add_typer(handoff_app, name="handoff")
app.add_typer(tsubame_app, name="tsubame")
app.add_typer(serve_app, name="serve")

ROOT = find_repo_root(Path(__file__).parent)


@app.callback()
def _main() -> None:
    pass


@app.command()
def version() -> None:
    rprint(f"yuka {__version__} (repo: {ROOT})")


@app.command()
def strategies(strategies_dir: Path = typer.Option(ROOT / "configs" / "strategies", "--dir")) -> None:
    """List usage strategies."""
    from .strategies import list_strategies

    t = Table("name", "description", "knobs")
    for s in list_strategies(strategies_dir):
        knobs = []
        if s.extra_instruction_paths or s.extra_instructions:
            knobs.append("extra-instructions")
        if s.agent_kwargs or s.agent_overrides:
            knobs.append("agent-kwargs")
        if s.skills:
            knobs.append("skills")
        if s.resume_trajectory:
            knobs.append("resume")
        t.add_row(s.name, s.description, ", ".join(knobs))
    rprint(t)


@app.command()
def matrix(
    experiment: Path = typer.Argument(..., help="Experiment YAML (configs/experiments/*.yaml)."),
    out: Path | None = typer.Option(None, help="Output dir for Harbor job configs (default configs/harbor/generated/<name>)."),
    print_commands: bool = typer.Option(True, help="Print the harbor run commands."),
) -> None:
    """Expand an experiment (agents x models x strategies) into Harbor job configs."""
    from .matrix import expand, load_experiment, preflight_cells, write_configs

    spec = load_experiment(experiment)
    cells = expand(spec, ROOT)
    preflight_cells(cells)   # Harbor's option-schema check now, not seven minutes into a cluster job
    out = out or ROOT / "configs" / "harbor" / "generated" / spec.name
    manifest = write_configs(cells, out, spec)
    rprint(f"[green]{len(cells)} job configs[/green] -> {out}  (manifest: {manifest})")
    if print_commands:
        for c in cells:
            rprint(f"  harbor run -c {shlex.quote(c.config_path)}")


@app.command()
def analyze(
    paths: list[Path] = typer.Argument(..., help="Job dirs, a jobs root, or trial dirs."),
    out: Path = typer.Option(..., "--out", "-o", help="Output directory for the analysis."),
    manifest: list[Path] = typer.Option([], help="matrix manifest.json files (cell labels)."),
    task_roots: list[Path] = typer.Option([ROOT / "tasks" / "chains", ROOT / "tasks" / "dev", ROOT / "tasks" / "derived"], "--task-root",
                                          help="Where task directories live (for baselines and hand-off metadata)."),
    tools: bool = typer.Option(True, help="Run ruff/bandit if installed."),
    details: bool = typer.Option(True, help="Keep per-step detail JSON (file-level metrics)."),
) -> None:
    """Compute trajectory, code-quality, hygiene and maintainability metrics; write report.md."""
    from .analysis.run import run

    roots = []
    for r in task_roots:
        if r.is_dir():
            roots.append(r)
            roots.extend(p for p in r.iterdir() if p.is_dir() and not (p / "task.toml").exists())
    res = run(paths, out, manifest_paths=manifest, task_roots=roots, run_tools=tools, keep_details=details)
    rprint(f"[green]analysed[/green] {res['trials']} trials / {res['steps']} steps -> {out}/report.md")


@handoff_app.command("compile")
def handoff_compile(
    job: list[Path] = typer.Option(..., "--job", help="Finished Harbor job dir(s) over chain tasks (repeatable)."),
    out: Path = typer.Option(..., "--out", help="Derived dataset directory, e.g. tasks/derived/pilot."),
    chains: Path = typer.Option(ROOT / "tasks" / "chains", help="Chain task dataset."),
    manifest: Path | None = typer.Option(None, help="matrix manifest.json (for predecessor labels)."),
    boundary: list[int] = typer.Option([], help="Hand-off after this many steps (repeatable; default: every boundary)."),
    min_reward: float = typer.Option(1.0, help="Only hand off from predecessor steps with reward >= this (use -1 for all)."),
    note: bool = typer.Option(True, help="Append a note that previous steps were done by someone else."),
    dedupe: bool = typer.Option(True, help="Skip predecessors whose snapshot is byte-identical (ignoring .git) to one already in the set."),
    quote_earlier: bool = typer.Option(True, help="End every successor step with the chain's earlier requests, quoted."),
) -> None:
    """Build successor tasks that start from predecessor workspace snapshots."""
    from .handoff import compile_handoffs

    man = read_json(manifest) if manifest else None
    total = 0
    for j in job:
        idx = compile_handoffs(j, chains, out, manifest=man, boundaries=boundary or None,
                               min_predecessor_reward=None if min_reward < 0 else min_reward, add_note=note, dedupe=dedupe,
                               quote_earlier=quote_earlier)
        dups = sum(len(e.get("duplicate_trials") or []) for e in read_json(out / "index.json", []))
        rprint(f"{j.name}: {len(idx)} derived tasks" + (f" ({dups} duplicate snapshots in the set so far skipped)" if dups else ""))
        total += len(idx)
    rprint(f"[green]{total} derived tasks[/green] -> {out}  (index.json updated)")


@tasks_app.command("list")
def tasks_list(dataset: list[Path] = typer.Argument(None)) -> None:
    from .tasks import iter_tasks

    datasets = dataset or [ROOT / "tasks" / "dev", ROOT / "tasks" / "chains"]
    t = Table("dataset", "task", "kind", "steps", "image")
    for ds in datasets:
        for task in iter_tasks(ds):
            t.add_row(ds.name, task.name, task.kind, " → ".join(task.steps) or "-", task.docker_image or task.image_tag)
    rprint(t)


@tasks_app.command("materialize")
def tasks_materialize(
    dataset: Path = typer.Argument(..., help="Source dataset (tasks/chains, tasks/dev, tasks/derived/<x>)."),
    out: Path = typer.Option(..., "--out"),
    sif_dir: Path | None = typer.Option(None, help="Use <sif_dir>/<image>.sif as docker_image (Apptainer backends)."),
    tag: str = typer.Option("latest", help="Docker tag when not using SIFs."),
    image: list[str] = typer.Option([], help="chain=image overrides, e.g. txnledger=ghcr.io/me/yuka-task-txnledger:1"),
    quote_earlier: bool = typer.Option(True, help="End every later chain step with the earlier requests, quoted."),
) -> None:
    """Copy a dataset with ``docker_image`` pinned for a given backend."""
    from .tasks import materialize

    overrides = dict(kv.split("=", 1) for kv in image)
    written = materialize(dataset, out, image_for=overrides or None, sif_dir=sif_dir, tag=tag, quote_earlier=quote_earlier)
    rprint(f"[green]{len(written)} tasks[/green] -> {out}")


@images_app.command("build")
def images_build(
    datasets: list[Path] = typer.Argument(None),
    tag: str = typer.Option("latest"),
    tars: Path | None = typer.Option(None, help="Also `docker save` every image into this dir."),
    sif: Path | None = typer.Option(None, help="Also convert tars to SIF (Apptainer-in-Docker) into this dir."),
    base_only: bool = typer.Option(False),
) -> None:
    """Build yuka-base and every task image (needs Docker)."""
    from . import images

    images.build_base(ROOT)
    if base_only:
        return
    built = images.build_tasks(datasets or [ROOT / "tasks" / "dev", ROOT / "tasks" / "chains"], tag=tag)
    rprint(f"[green]built[/green] {built}")
    if tars or sif:
        tar_dir = tars or (ROOT / "build" / "tars")
        tar_paths = images.save_tars(built, tar_dir)
        if sif:
            images.tars_to_sif(tar_paths, sif)


@tsubame_app.command("plan")
def tsubame_plan(
    manifest: Path = typer.Argument(..., help="matrix manifest.json"),
    out: Path = typer.Option(..., "--out", help="Directory for generated qsub scripts."),
    template: Path = typer.Option(ROOT / "scripts" / "tsubame" / "job_harbor.sh"),
    resource: str | None = typer.Option(None, help="AGE resource, e.g. node_f=1; default: YUKA_RESOURCE from --model-env, else node_f=1."),
    walltime: str = typer.Option("23:50:00"),
    group: str = typer.Option("tga-aca-bench"),
    n_concurrent: int = typer.Option(8),
    env_file: str = typer.Option("$HOME/yuka/configs/tsubame.env", help="Sourced by the job for paths/model settings."),
    model_env: str | None = typer.Option(None, help="configs/tsubame/models/<name>.env sourced after env-file (model, TP, resource)."),
    bundle: bool = typer.Option(True, help="One qsub script runs every cell of the manifest concurrently against one model server; --no-bundle writes one script per cell."),
    bundle_by: str | None = typer.Option(None, "--bundle-by", help="Split the bundle: 'agent' writes one script (one allocation, one server) per agent label."),
    load_test: bool = typer.Option(False, "--load-test", help="Run scripts/tsubame/load_test.py after the server is up, before any cell (replaces `qsub -v YUKA_LOAD_TEST=1`, an option the TSUBAME AI-agent policy does not allow)."),
) -> None:
    """Write qsub scripts for a matrix: one allocation per bundle (default: all cells of the manifest), resumable."""
    if bundle_by not in (None, "agent"):
        raise typer.BadParameter("--bundle-by takes 'agent'")
    out.mkdir(parents=True, exist_ok=True)
    data = read_json(manifest)
    tmpl = template.read_text()
    if resource is None and model_env:
        m = re.search(r"^export YUKA_RESOURCE=(\S+)", (ROOT / model_env).read_text() if not Path(model_env).is_absolute() else Path(model_env).read_text(), re.M)
        resource = m.group(1) if m else None
    resource = resource or "node_f=1"
    cells = data["cells"]
    if not bundle:
        groups = [[c] for c in cells]
    elif bundle_by == "agent":
        by_agent: dict[str, list] = {}
        for c in cells:
            by_agent.setdefault(c.get("agent_label") or c["agent"], []).append(c)
        groups = list(by_agent.values())
    else:
        groups = [cells]
    scripts = []
    for grp in groups:
        if not grp:
            continue
        stem = f"{data['experiment']}__{grp[0].get('model_label') or 'bundle'}" if bundle else grp[0]["job_name"]
        config_dir = str(Path(grp[0]["config_path"]).parent)
        if bundle and bundle_by == "agent":
            # Each job regenerates the cell configs with its own server's URL (`yuka matrix --out $CONFIG_DIR`):
            # two jobs sharing one directory would overwrite each other's endpoint, so each gets its own.
            suffix = f"__{grp[0].get('agent_label') or grp[0]['agent']}"
            stem += suffix
            config_dir += suffix
        script = tmpl
        for k, v in {"__JOB_NAME__": stem, "__JOB_NAMES__": " ".join(c["job_name"] for c in grp), "__CONFIG_DIR__": config_dir,
                     "__EXPERIMENT__": data.get("experiment_path", ""), "__RESOURCE__": resource, "__WALLTIME__": walltime,
                     "__GROUP__": group, "__N_CONCURRENT__": str(n_concurrent), "__ENV_FILE__": env_file, "__MODEL_ENV__": model_env or "",
                     "__LOAD_TEST__": "1" if load_test else "0"}.items():
            script = script.replace(k, v)
        path = out / f"{stem}.sh"
        path.write_text(script)
        scripts.append(path)
    (out / "logs").mkdir(exist_ok=True)   # the scripts say `-cwd -o logs/`: without the directory the job cannot write its output
    # TSUBAME AI-agent policy (handbook §8.7): every submission passes -g, and consecutive qsub calls are >= 2 s apart.
    (out / "submit_all.sh").write_text("#!/bin/bash\n# Submit every script; add -hold_jid to chain allocations past 24h.\n"
                                       "# Serial, >= 2 s between qsub calls (TSUBAME AI-agent policy, docs/tsubame.md).\n"
                                       "set -e\ncd \"$(dirname \"$0\")\"\n" +
                                       "\nsleep 3\n".join(f"qsub -g {group} {p.name}" for p in scripts) + "\n")
    rprint(f"[green]{len(scripts)} qsub scripts[/green] -> {out} (submit_all.sh; resource {resource}, walltime {walltime})")
    for name in _finished_job_dirs(env_file, [c["job_name"] for c in cells]):
        rprint(f"[red]{name} already has a final result.json under JOBS_DIR[/red]: the job script refuses to resume a finished cell; "
               "move the old job dir to $JOBS_DIR/invalid/<reason>/ before submitting")


def _finished_job_dirs(env_file: str, job_names: list[str]) -> list[str]:
    """Job names whose dir under the env file's JOBS_DIR already holds a job-level result.json (login node only)."""
    import subprocess

    probe = subprocess.run(["bash", "-c", f'source "{env_file}" 2>/dev/null && printf %s "${{JOBS_DIR:-}}"'], capture_output=True, text=True)
    jobs_dir = probe.stdout.strip()
    if probe.returncode != 0 or not jobs_dir or not Path(jobs_dir).is_dir():
        return []
    return [n for n in job_names if (Path(jobs_dir) / n / "result.json").is_file()]


SERVING_DIR = ROOT / "configs" / "serving"


def _serve_ctx(profile: str):
    from .serving import ServeState, load_profile

    prof = load_profile(profile, SERVING_DIR)
    return prof, ServeState(prof)


@serve_app.command("profiles")
def serve_profiles() -> None:
    """List serving profiles."""
    from .serving import load_profile

    t = Table("profile", "backend", "launcher", "model", "endpoint")
    for path in sorted(SERVING_DIR.glob("*.y*ml")):
        try:
            prof = load_profile(path, SERVING_DIR)
            t.add_row(prof.name, prof.backend, prof.launcher, prof.served_model_name, prof.base_url)
        except Exception as exc:  # unexpanded variables on another host are expected
            t.add_row(path.stem, "?", "?", f"[red]{type(exc).__name__}: {str(exc)[:60]}[/red]", "")
    rprint(t)


@serve_app.command("install")
def serve_install(profile: str = typer.Option(..., "--profile", "-p"), force: bool = typer.Option(False)) -> None:
    """Create the native serving venv (hash-locked when the profile has a lock)."""
    from .serving import install

    prof, _ = _serve_ctx(profile)
    rprint(f"[green]interpreter[/green] {install(prof, ROOT, force=force)}")


@serve_app.command("preflight")
def serve_preflight(profile: str = typer.Option(..., "--profile", "-p")) -> None:
    """Check interpreter/SIF, model path and free GPU memory without starting anything."""
    from .serving import preflight

    prof, _ = _serve_ctx(profile)
    problems = preflight(prof)
    if problems:
        rprint("[red]preflight failed[/red]\n  - " + "\n  - ".join(problems))
        raise typer.Exit(1)
    rprint(f"[green]ok[/green] {prof.name}: {prof.backend}/{prof.launcher} -> {prof.base_url}")


@serve_app.command("start")
def serve_start(profile: str = typer.Option(..., "--profile", "-p"), wait: bool = typer.Option(True),
                skip_preflight: bool = typer.Option(False)) -> None:
    """Start the server (detached) and, by default, wait until it answers."""
    from .serving import start

    prof, state = _serve_ctx(profile)
    try:
        info = start(prof, state, wait=wait, skip_preflight=skip_preflight)
    except (RuntimeError, TimeoutError) as exc:
        rprint(f"[red]{exc}[/red]")
        raise typer.Exit(1)
    rprint(json.dumps(info, indent=2))


@serve_app.command("ready")
def serve_ready(profile: str = typer.Option(..., "--profile", "-p")) -> None:
    """Block until the running server answers /health and /v1/models and passes the probe."""
    from .serving import ready

    prof, state = _serve_ctx(profile)
    rprint(json.dumps(ready(prof, state), indent=2))


@serve_app.command("probe")
def serve_probe(profile: str = typer.Option(..., "--profile", "-p"),
                mode: str = typer.Option(None, help='"tools" (default from profile), "chat" or "none".')) -> None:
    """Send one agent-shaped chat completion (dummy tool, tool_choice auto) to the running server; exit 1 if it is rejected."""
    from .serving import probe

    prof, state = _serve_ctx(profile)
    try:
        rprint(json.dumps(probe(prof, state, mode), indent=2))
    except (RuntimeError, TimeoutError) as exc:
        rprint(f"[red]{exc}[/red]")
        raise typer.Exit(1)


@serve_app.command("status")
def serve_status(profile: str = typer.Option(..., "--profile", "-p")) -> None:
    from .serving import status

    prof, state = _serve_ctx(profile)
    rprint(json.dumps(status(prof, state), indent=2))


@serve_app.command("stop")
def serve_stop(profile: str = typer.Option(..., "--profile", "-p")) -> None:
    from .serving import stop

    _, state = _serve_ctx(profile)
    rprint(stop(state))


@serve_app.command("logs")
def serve_logs(profile: str = typer.Option(..., "--profile", "-p"), n: int = typer.Option(60)) -> None:
    from .serving import logs

    _, state = _serve_ctx(profile)
    print(logs(state, n))


@serve_app.command("env")
def serve_env(profile: str = typer.Option(..., "--profile", "-p")) -> None:
    """Print shell exports (YUKA_BASE_URL, YUKA_API_KEY, YUKA_MODEL): eval "$(yuka serve env -p X)"."""
    from .serving import env_exports

    prof, state = _serve_ctx(profile)
    print(env_exports(prof, state), end="")


if __name__ == "__main__":
    app()
