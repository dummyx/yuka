"""Prepare one finished Harbor cell for `harbor job resume` against a server at a new address.

Why this exists (2026-12-01, E44, Harbor 0.25.0): `harbor job resume` plans the trials from the
cell's `config.json` and matches them against the stored `config.json` of every existing trial
(`Job._init_remaining_trial_configs`, equality over the whole trial config, `base_url` included).
`yuka serve` picks a free port per allocation, so the address changes between allocations. Rewriting
only the cell-level `base_url` leaves every finished trial unmatched and Harbor stops with
`ValueError: Existing trial config does not match planned job config.` before it runs anything.

What it does, in this order, and it changes nothing until every check has passed:

1. sorts the cell's trials into `keep` (finished) and `redo` (trial-level exception in --filter);
   refuses if a `redo` trial has agent output or step results, or if a trial dir has no result;
2. copies the cell's `config.json`, `result.json` and every trial's `config.json` to --backup-dir
   (kept if already there, so the first copy is the original);
3. replaces the `base_url` value in the cell config, in every trial config and in the cell's
   `lock.json` by --base-url (text replacement of that one value; nothing else in the files changes).
   The address inside each trial's `result.json` and own `lock.json` is left as the run wrote it;
4. asks Harbor itself how it now reads the cell: every existing trial must match the plan
   (`Job.create`), and the job lock Harbor resolves must equal the stored `lock.json`, compared
   exactly as `job.run()` does before it starts anything (`_init_job_lock` + `JobLock.__eq__`). If
   either fails, the files are put back as they were.

Second form (2026-12-02, jobs 9640495/9640496): step 3 did not touch `lock.json` and step 4 stopped at
`Job.create`, which never builds the lock. `harbor job resume` then refused all eight cells with
`FileExistsError: ... lock.json that does not match the resolved job lock`; the only differing field was
`agent.base_url` in every trial entry (`lock_diff.py`).

After it, `harbor job resume -p <cell> -f <filter...>` removes the `redo` trials and runs exactly
those. With --check-after it only reports the cell's state (trials, remaining filter exceptions).

    uv run python resume_prepare.py <cell_dir> --base-url "$YUKA_BASE_URL" --backup-dir <dir> \
        -f EnvironmentStartTimeoutError -f CancelledError
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path


def fail(msg: str) -> None:
    print(f"resume_prepare: REFUSING: {msg}", flush=True)
    sys.exit(2)


def trial_dirs(cell: Path) -> list[Path]:
    return sorted(p for p in cell.iterdir() if p.is_dir())


def classify(cell: Path, filters: set[str]) -> tuple[list[Path], list[Path]]:
    keep, redo = [], []
    for t in trial_dirs(cell):
        rp, cp = t / "result.json", t / "config.json"
        if not rp.is_file() or not cp.is_file():
            fail(f"{t.name} has no result.json or config.json; Harbor would delete it on resume")
        r = json.loads(rp.read_text())
        exc = (r.get("exception_info") or {}).get("exception_type")
        if exc in filters:
            if r.get("agent_execution") is not None or r.get("step_results"):
                fail(f"{t.name} ended with {exc} but has agent output or step results; not removing a started trial")
            redo.append(t)
        else:
            keep.append(t)
    return keep, redo


def replace_base_url(path: Path, current: list[str], new: str) -> bool:
    """Replace the base_url value(s) in a Harbor config by text; return whether the file changed."""
    text = path.read_text()
    out = text
    for cur in sorted(set(current)):
        if cur == new:
            continue
        old_s, new_s = f'"base_url": {json.dumps(cur)}', f'"base_url": {json.dumps(new)}'
        if old_s not in out:
            fail(f"{path}: expected the text {old_s} and did not find it")
        out = out.replace(old_s, new_s)
    if out == text:
        return False
    path.write_text(out)
    return True


def harbor_view(cell: Path) -> tuple[int, int, bool]:
    """(existing trials Harbor matched, trials it would still run, resolved job lock equals lock.json)."""
    from harbor.job import Job
    from harbor.models.job.config import JobConfig
    from harbor.models.job.lock import JobLock

    cfg = JobConfig.model_validate_json((cell / "config.json").read_text())
    cfg.jobs_dir = cell.parent
    cfg.job_name = cell.name
    job = asyncio.run(Job.create(cfg))
    # job.run() builds the lock from the planned trials and refuses a job dir whose lock.json differs
    # (Job._write_job_lock); build it the same way here, without writing anything.
    job._init_job_lock()
    lock_path = cell / "lock.json"
    lock_ok = (not lock_path.is_file()) or JobLock.model_validate_json(lock_path.read_text()) == job._job_lock
    return len(job._existing_trial_configs), len(job._remaining_trial_configs), lock_ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cell", type=Path)
    ap.add_argument("--base-url")
    ap.add_argument("--backup-dir", type=Path)
    ap.add_argument("-f", "--filter", action="append", default=[])
    ap.add_argument("--check-after", action="store_true", help="report the cell's state and change nothing")
    args = ap.parse_args()
    cell: Path = args.cell
    filters = set(args.filter)
    if not (cell / "config.json").is_file():
        fail(f"{cell}/config.json is missing")

    if args.check_after:
        n = left = 0
        for t in trial_dirs(cell):
            rp = t / "result.json"
            if not rp.is_file():
                print(f"resume_prepare: after: {t.name} has no result.json")
                continue
            n += 1
            exc = (json.loads(rp.read_text()).get("exception_info") or {}).get("exception_type")
            left += exc in filters
        print(f"resume_prepare: after: {cell.name}: {n} trials with a result, {left} still ended with {sorted(filters)}", flush=True)
        sys.exit(1 if left else 0)

    if not args.base_url or not args.backup_dir:
        fail("--base-url and --backup-dir are required")
    new = args.base_url

    keep, redo = classify(cell, filters)
    job_cfg = json.loads((cell / "config.json").read_text())
    job_urls = [a.get("base_url") for a in job_cfg.get("agents", [])]
    if not job_urls or any(not u for u in job_urls):
        fail("the cell config has an agent without base_url")
    trial_urls: dict[Path, str] = {}
    for t in keep + redo:
        u = (json.loads((t / "config.json").read_text()).get("agent") or {}).get("base_url")
        if not u:
            fail(f"{t.name}/config.json has no agent.base_url")
        trial_urls[t] = u
    print(f"resume_prepare: {cell.name}: {len(keep)} finished, {len(redo)} to run again "
          f"({', '.join(t.name for t in redo) or 'none'}); "
          f"stored addresses {sorted(set(job_urls) | set(trial_urls.values()))} -> {new}", flush=True)

    # Backup first; an existing backup is the original and is never overwritten.
    bdir = args.backup_dir / cell.name
    bdir.mkdir(parents=True, exist_ok=True)
    pairs = [(cell / "config.json", bdir / "config.json")]
    for name in ("result.json", "lock.json"):
        if (cell / name).is_file():
            pairs.append((cell / name, bdir / name))
    for t in keep + redo:
        (bdir / t.name).mkdir(exist_ok=True)
        pairs.append((t / "config.json", bdir / t.name / "config.json"))
    for src, dst in pairs:
        if not dst.exists():
            shutil.copy2(src, dst)

    before = {src: src.read_text() for src, _ in pairs if src.name in ("config.json", "lock.json")}
    replace_base_url(cell / "config.json", job_urls, new)
    for t, u in trial_urls.items():
        replace_base_url(t / "config.json", [u], new)
    lock_path = cell / "lock.json"
    if lock_path.is_file():
        lock_urls = [(tr.get("agent") or {}).get("base_url") for tr in json.loads(lock_path.read_text()).get("trials", [])]
        if any(not u for u in lock_urls):
            for src, text in before.items():
                src.write_text(text)
            fail("lock.json has a trial entry without agent.base_url; configs restored")
        try:
            replace_base_url(lock_path, lock_urls, new)
        except SystemExit:
            for src, text in before.items():
                src.write_text(text)
            print("resume_prepare: configs restored", flush=True)
            raise

    try:
        existing, remaining, lock_ok = harbor_view(cell)
        # `remaining` is above 0 only if trial dirs are already gone (an earlier resume attempt removed them).
        ok = existing == len(keep) + len(redo) and lock_ok
        why = (f"Harbor matched {existing} of {len(keep) + len(redo)} existing trials; {remaining} planned trials have no dir yet; "
               f"resolved job lock {'equals' if lock_ok else 'DIFFERS FROM'} lock.json")
    except Exception as e:  # Harbor refused the cell: put the configs back
        ok, why = False, f"Harbor refused the cell: {type(e).__name__}: {e}"
    if not ok:
        for src, text in before.items():
            src.write_text(text)
        fail(f"{why}; configs restored")
    print(f"resume_prepare: {cell.name}: ok, {why}; the resume will run {remaining + len(redo)}", flush=True)


if __name__ == "__main__":
    main()
