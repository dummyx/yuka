from __future__ import annotations

import importlib.util
from pathlib import Path

from yuka.tasks import iter_tasks, materialize, reference_workspace

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_v2_suites_discover_and_materialize(tmp_path: Path) -> None:
    gf = iter_tasks(ROOT / "tasks/v2-greenfield")
    bf = iter_tasks(ROOT / "tasks/v2-brownfield")
    assert len(gf) == 5
    assert len(bf) == 6
    assert all(len(t.steps) == 1 for t in gf + bf)

    # Materialize for Singularity (.sif) and check image pinning reuses parent chain SIFs
    gf_out = tmp_path / "gf-sif"
    bf_out = tmp_path / "bf-sif"
    materialize(ROOT / "tasks/v2-greenfield", gf_out, sif_dir=Path("/fake/sif"))
    materialize(ROOT / "tasks/v2-brownfield", bf_out, sif_dir=Path("/fake/sif"))
    for t in iter_tasks(gf_out) + iter_tasks(bf_out):
        assert t.docker_image == f"/fake/sif/yuka-task-{t.chain}.sif"


def test_perf_probe_is_bit_exact_deterministic(tmp_path: Path) -> None:
    perf = _load("perf_probe", "scripts/perf_probe.py")
    ws = reference_workspace(ROOT / "tasks/chains/ratelimit", "hardening", tmp_path / "ref")
    r1 = perf.probe_workspace(ws, "ratelimit", "hardening")
    r2 = perf.probe_workspace(ws, "ratelimit", "hardening")
    assert r1["perf_error"] == ""
    assert r1["ins_n"] == r2["ins_n"]
    assert r1["ins_5n"] == r2["ins_5n"]
    assert 4.5 <= r1["ins_scale"] <= 5.5
    assert r1["superlinear"] is False
