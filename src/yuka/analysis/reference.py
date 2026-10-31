"""Distance between an agent's workspace and the chain's reference solution for that step.

Reference solutions are cumulative snapshots (``steps/<step>/solution/files`` overlaid on
``environment/repo``), so for every step there is a known-good workspace to compare with.
The distance is a design signal, not a grade: an agent may legitimately solve a step with a
different structure. The hypothesis under test is that *drift from the reference* (extra API,
missing API, much more code) predicts how hard the result is for a successor to extend.
"""

from __future__ import annotations

import ast
import difflib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .code import IGNORE_DIRS, SOURCE_EXT, _normalise_line, is_test_path, iter_source_files


@dataclass
class ReferenceMetrics:
    available: bool = False
    similarity: float | None = None  # 0..1, size-weighted difflib ratio over source files
    diff_lines: int | None = None  # code lines added + removed relative to the reference
    sloc_ratio: float | None = None  # workspace code lines / reference code lines (>1 = bloat)
    files_missing: int = 0  # reference source files absent from the workspace
    files_extra: int = 0  # workspace source files not in the reference
    api_recall: float | None = None  # share of the reference's public symbols present
    api_precision: float | None = None  # share of the workspace's public symbols that the reference has
    api_jaccard: float | None = None
    api_signature_mismatch: int = 0  # shared symbols whose parameter lists differ
    api_missing: list[str] = field(default_factory=list)
    api_extra: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _read_tree(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    root = Path(root)
    if not root.is_dir():
        return out
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in SOURCE_EXT:
            continue
        rel = path.relative_to(root)
        if any(part in IGNORE_DIRS for part in rel.parts) or is_test_path(str(rel)):
            continue
        try:
            out[str(rel)] = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return out


def find_chain_dir(task_path: Path | None, chain: str | None, chain_roots: list[Path], step_name: str) -> Path | None:
    """The chain task directory that holds ``steps/<step_name>/solution/files``."""
    candidates: list[Path] = []
    if task_path:
        candidates.append(Path(task_path))
    if chain:
        candidates.extend(Path(r) / chain for r in chain_roots)
    for cand in candidates:
        if (cand / "steps" / step_name / "solution" / "files").is_dir():
            return cand
    return None


def reference_sources(chain_dir: Path, step_name: str) -> dict[str, str]:
    """Reference workspace for ``step_name``: the initial repo with the step's cumulative solution on top."""
    files = _read_tree(Path(chain_dir) / "environment" / "repo")
    files.update(_read_tree(Path(chain_dir) / "steps" / step_name / "solution" / "files"))
    return files


def workspace_sources(workspace: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in iter_source_files(Path(workspace)):
        rel = str(path.relative_to(workspace))
        if is_test_path(rel):
            continue
        try:
            out[rel] = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return out


def public_api(sources: dict[str, str]) -> dict[str, tuple[str, ...]]:
    """``module.Class.method`` / ``module.function`` -> parameter names (without self/cls)."""
    api: dict[str, tuple[str, ...]] = {}
    for rel, text in sources.items():
        if not rel.endswith(".py"):
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        module = rel[:-3].replace("/", ".").removesuffix(".__init__")

        def params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ...]:
            a = fn.args
            names = [x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs] if x.arg not in {"self", "cls"}]
            if a.vararg:
                names.append("*" + a.vararg.arg)
            if a.kwarg:
                names.append("**" + a.kwarg.arg)
            return tuple(names)

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                api[f"{module}.{node.name}"] = params(node)
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                api[f"{module}.{node.name}"] = ()
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and (not sub.name.startswith("_") or sub.name == "__init__"):
                        api[f"{module}.{node.name}.{sub.name}"] = params(sub)
    return api


def _code_lines(text: str) -> list[str]:
    return [n for n in (_normalise_line(ln) for ln in text.splitlines()) if n]


def compare(workspace: dict[str, str], reference: dict[str, str]) -> ReferenceMetrics:
    m = ReferenceMetrics()
    if not reference:
        return m
    m.available = True
    weighted = 0.0
    weight = 0
    diff = 0
    ws_lines = ref_lines = 0
    for rel in sorted(set(workspace) | set(reference)):
        a = _code_lines(workspace.get(rel, ""))
        b = _code_lines(reference.get(rel, ""))
        ws_lines += len(a)
        ref_lines += len(b)
        if rel not in workspace:
            m.files_missing += 1
        if rel not in reference:
            m.files_extra += 1
        w = max(len(a), len(b))
        if w == 0:
            continue
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        matches = sum(bl.size for bl in sm.get_matching_blocks())
        weighted += w * (2.0 * matches / (len(a) + len(b)))
        weight += w
        diff += len(a) + len(b) - 2 * matches
    m.similarity = (weighted / weight) if weight else None
    m.diff_lines = diff
    m.sloc_ratio = (ws_lines / ref_lines) if ref_lines else None
    ws_api, ref_api = public_api(workspace), public_api(reference)
    if ref_api or ws_api:
        shared = set(ws_api) & set(ref_api)
        m.api_recall = (len(shared) / len(ref_api)) if ref_api else None
        m.api_precision = (len(shared) / len(ws_api)) if ws_api else None
        union = set(ws_api) | set(ref_api)
        m.api_jaccard = len(shared) / len(union) if union else None
        m.api_signature_mismatch = sum(1 for s in shared if ws_api[s] != ref_api[s])
        m.api_missing = sorted(set(ref_api) - shared)
        m.api_extra = sorted(set(ws_api) - shared)
    return m


def compute(workspace: Path | None, chain_dir: Path | None, step_name: str) -> ReferenceMetrics:
    if not workspace or not chain_dir or not Path(workspace).is_dir():
        return ReferenceMetrics()
    return compare(workspace_sources(Path(workspace)), reference_sources(chain_dir, step_name))
