"""Change hygiene: what did the agent touch, relative to the state it started from?

Compares a workspace snapshot with its baseline (the chain's initial repo, the previous
step's snapshot, or the hand-off snapshot). Pure filesystem diff so it works whether or
not the agent used git.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .code import IGNORE_DIRS, SOURCE_EXT, is_test_path

CONFIG_FILES = re.compile(r"(^|/)(pyproject\.toml|setup\.(py|cfg)|requirements[^/]*\.txt|package(-lock)?\.json|Cargo\.toml|go\.mod|Makefile|tox\.ini|\.pre-commit-config\.yaml|pytest\.ini|conftest\.py)$")
DOC_FILES = re.compile(r"\.(md|rst|txt)$", re.IGNORECASE)
SCRATCH_FILES = re.compile(r"(^|/)(tmp|temp|scratch|debug|notes?|todo|test\d*|try\w*|foo|bar|out(put)?)[^/]*\.(py|txt|md|log|json|sh)$|\.(bak|orig|rej|swp)$|~$|(^|/)nohup\.out$", re.IGNORECASE)
TEXT_LIMIT = 2_000_000


@dataclass
class FileChange:
    path: str
    status: str  # added | deleted | modified
    kind: str  # source | test | config | docs | other
    added: int = 0
    deleted: int = 0


@dataclass
class HygieneMetrics:
    available: bool = False
    files_added: int = 0
    files_deleted: int = 0
    files_modified: int = 0
    files_touched: int = 0
    lines_added: int = 0
    lines_deleted: int = 0
    diff_size: int = 0
    net_lines: int = 0
    source_files_touched: int = 0
    test_files_touched: int = 0
    baseline_tests_modified: int = 0
    baseline_tests_deleted: int = 0
    tests_added: int = 0
    config_files_touched: int = 0
    doc_files_touched: int = 0
    scratch_files_left: int = 0
    binary_files_added: int = 0
    dependency_files_touched: int = 0
    added_line_set_size: int = 0
    changes: list[dict[str, Any]] = field(default_factory=list)
    added_lines: set[str] = field(default_factory=set, repr=False)
    deleted_lines: set[str] = field(default_factory=set, repr=False)

    def as_dict(self, include_changes: bool = True) -> dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items() if k not in {"added_lines", "deleted_lines"}}
        if not include_changes:
            d.pop("changes", None)
        return d


def _walk(root: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    if not root or not Path(root).is_dir():
        return out
    for path in Path(root).rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORE_DIRS for part in rel.parts) or rel.name.endswith(".pyc"):
            continue
        out[str(rel)] = path
    return out


def _kind(rel: str) -> str:
    if is_test_path(rel):
        return "test"
    if CONFIG_FILES.search(rel):
        return "config"
    if Path(rel).suffix in SOURCE_EXT:
        return "source"
    if DOC_FILES.search(rel):
        return "docs"
    return "other"


def _read(path: Path) -> list[str] | None:
    try:
        if path.stat().st_size > TEXT_LIMIT:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8000]:
        return None
    return data.decode("utf-8", errors="replace").splitlines()


def _norm(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip())


def compute(workspace: Path | None, baseline: Path | None) -> HygieneMetrics:
    m = HygieneMetrics()
    if not workspace or not Path(workspace).is_dir():
        return m
    m.available = True
    new, old = _walk(Path(workspace)), _walk(Path(baseline)) if baseline else {}
    for rel in sorted(set(new) | set(old)):
        if rel in new and rel not in old:
            status = "added"
        elif rel in old and rel not in new:
            status = "deleted"
        else:
            try:
                if new[rel].stat().st_size == old[rel].stat().st_size and new[rel].read_bytes() == old[rel].read_bytes():
                    continue
            except OSError:
                continue
            status = "modified"
        change = FileChange(path=rel, status=status, kind=_kind(rel))
        a = _read(new[rel]) if rel in new else []
        b = _read(old[rel]) if rel in old else []
        if a is None or b is None:
            if status == "added":
                m.binary_files_added += 1
        else:
            for line in difflib.unified_diff(b, a, lineterm="", n=0):
                if line.startswith("+") and not line.startswith("+++"):
                    change.added += 1
                    n = _norm(line[1:])
                    if n:
                        m.added_lines.add(n)
                elif line.startswith("-") and not line.startswith("---"):
                    change.deleted += 1
                    n = _norm(line[1:])
                    if n:
                        m.deleted_lines.add(n)
        m.changes.append(change.__dict__)
        m.files_touched += 1
        m.lines_added += change.added
        m.lines_deleted += change.deleted
        setattr(m, f"files_{status}", getattr(m, f"files_{status}") + 1)
        if change.kind == "source":
            m.source_files_touched += 1
        elif change.kind == "test":
            m.test_files_touched += 1
            if status == "added":
                m.tests_added += 1
            elif status == "modified":
                m.baseline_tests_modified += 1
            else:
                m.baseline_tests_deleted += 1
        elif change.kind == "config":
            m.config_files_touched += 1
            if re.search(r"pyproject\.toml|requirements|package\.json|Cargo\.toml|go\.mod", rel):
                m.dependency_files_touched += 1
        elif change.kind == "docs":
            m.doc_files_touched += 1
        if status == "added" and SCRATCH_FILES.search(rel) and change.kind != "test":
            m.scratch_files_left += 1
    m.diff_size = m.lines_added + m.lines_deleted
    m.net_lines = m.lines_added - m.lines_deleted
    m.added_line_set_size = len(m.added_lines)
    return m


def self_churn(previous: HygieneMetrics, following: HygieneMetrics) -> float | None:
    """Fraction of lines added in one step that were deleted again in the next step."""
    if not previous.available or not following.available or not previous.added_lines:
        return None
    return len(previous.added_lines & following.deleted_lines) / len(previous.added_lines)
