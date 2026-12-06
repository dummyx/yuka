"""Read-only: show how Harbor's resolved job lock differs from a cell's stored lock.json.

Harbor 0.25 `job.run()` rebuilds the job lock from the planned trial configs and refuses the job dir when
it differs from the stored `lock.json` (`Job._write_job_lock`, equality over schema version,
`n_concurrent_trials`, retry config and the unordered per-trial locks). `Job.create` alone never builds
the lock, so a preflight that stops there cannot see this (E44 second resume form, 2026-12-02).

This builds the lock the same way (`Job.create` + `_init_job_lock`) and prints every differing field. It
writes nothing; run it on a copy of the cell's JSON files when in doubt.

    uv run python lock_diff.py <cell_dir>
"""
from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path


def diff(a, b, path="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: {'missing in stored' if k not in a else 'missing in resolved'}")
            else:
                out += diff(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b, strict=True)) for d in diff(x, y, f"{path}[{i}]")]
    return [] if a == b else [f"{path}: stored {json.dumps(a, default=str)[:160]} -> resolved {json.dumps(b, default=str)[:160]}"]


def resolved_lock(cell: Path):
    from harbor.job import Job
    from harbor.models.job.config import JobConfig

    cfg = JobConfig.model_validate_json((cell / "config.json").read_text())
    cfg.jobs_dir = cell.parent
    cfg.job_name = cell.name
    job = asyncio.run(Job.create(cfg))
    job._init_job_lock()
    return job._job_lock


def main() -> int:
    from harbor.models.job.lock import JobLock

    cell = Path(sys.argv[1])
    stored = JobLock.model_validate_json((cell / "lock.json").read_text())
    new = resolved_lock(cell)
    print(f"equal: {stored == new}")
    print(f"schema {stored.schema_version} -> {new.schema_version}; n_concurrent {stored.n_concurrent_trials} -> "
          f"{new.n_concurrent_trials}; retry equal {stored.retry == new.retry}; trials {len(stored.trials)} -> {len(new.trials)}")
    sk = Counter(repr(t._equality_key()) for t in stored.trials)
    nk = Counter(repr(t._equality_key()) for t in new.trials)
    old_only = [t for t in stored.trials if (sk - nk)[repr(t._equality_key())]]
    new_only = [t for t in new.trials if (nk - sk)[repr(t._equality_key())]]
    print(f"trial locks only in stored: {len(old_only)}, only in resolved: {len(new_only)}")
    fields: Counter[str] = Counter()
    for o in old_only:
        # pair with the resolved trial lock of the same task whose dump differs least
        cands = [n for n in new_only if n.task.model_dump(mode="json") == o.task.model_dump(mode="json")] or new_only
        if not cands:
            continue
        od = o.model_dump(mode="json", exclude_none=True)
        best = min((diff(od, n.model_dump(mode="json", exclude_none=True)) for n in cands), key=len)
        for d in best:
            fields[d.split(":")[0]] += 1
        if o is old_only[0]:
            print("first unmatched trial lock, differing fields:")
            for d in best:
                print("   ", d)
    if fields:
        print("differing field paths over all unmatched trial locks:")
        for f, n in fields.most_common():
            print(f"   {n:3d}  {f}")
    return 0 if stored == new else 1


if __name__ == "__main__":
    sys.exit(main())
