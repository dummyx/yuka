"""Static code-quality metrics on a workspace snapshot.

Python gets the full treatment (radon complexity / maintainability index / Halstead, an AST
pass for structure and smells, optional ruff and bandit). Other languages fall back to
``lizard`` (cyclomatic complexity, NLOC, parameters, function length) and line counts.
Duplication is a language-agnostic normalised-line window measure. Design-level signals
(cognitive complexity, cohesion, coupling, defensive density, naming, magic numbers, test
assertion density) come from ``structure.py`` and are merged into the same flat record.

Everything here is a *signal*, not a verdict: the maintainability study asks which of these
signals, if any, predict downstream success of another agent.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import tokenize
from collections import Counter
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Any

SOURCE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt", ".rb", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".php", ".swift", ".scala", ".sh"}
IGNORE_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "dist", "build", ".yuka_handoff", "site-packages"}
TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__)(/|$)|(^|/)test_[^/]+\.py$|_test\.(py|go|rs|ts|js)$|\.spec\.(ts|js)$|conftest\.py$")
SMELL_PATTERNS = {
    "todo_comments": re.compile(r"#\s*(TODO|FIXME|XXX|HACK)\b|//\s*(TODO|FIXME|XXX|HACK)\b"),
    "noqa_or_type_ignore": re.compile(r"#\s*(noqa|type:\s*ignore)"),
    "print_debugging": re.compile(r"^\s*print\(|console\.log\(", re.MULTILINE),
}
SECURITY_PATTERNS = {
    "eval_exec": re.compile(r"\b(eval|exec)\s*\("),
    "shell_true": re.compile(r"shell\s*=\s*True"),
    "os_system": re.compile(r"\bos\.system\s*\("),
    "pickle_load": re.compile(r"\bpickle\.loads?\s*\("),
    "yaml_unsafe_load": re.compile(r"\byaml\.load\s*\((?![^)]*Loader)"),
    "hardcoded_secret": re.compile(r"(password|secret|api_key|token)\s*=\s*['\"][^'\"]{6,}['\"]", re.IGNORECASE),
}
DUP_WINDOW = 6


@dataclass
class FunctionInfo:
    name: str
    lines: int
    params: int
    complexity: int
    nesting: int
    has_docstring: bool
    annotated: bool


@dataclass
class CodeMetrics:
    available: bool = False
    language_counts: dict[str, int] = field(default_factory=dict)
    n_source_files: int = 0
    n_test_files: int = 0
    loc: int = 0
    sloc: int = 0
    comment_lines: int = 0
    comment_ratio: float = 0.0
    test_sloc: int = 0
    test_to_code_ratio: float = 0.0
    n_test_functions: int = 0
    n_functions: int = 0
    n_classes: int = 0
    cc_mean: float | None = None
    cc_max: int = 0
    cc_total: int = 0
    pct_functions_cc_gt_10: float = 0.0
    mi_mean: float | None = None
    mi_min: float | None = None
    halstead_volume: float | None = None
    halstead_difficulty: float | None = None
    halstead_effort: float | None = None
    function_length_mean: float | None = None
    function_length_max: int = 0
    long_functions: int = 0
    params_max: int = 0
    nesting_max: int = 0
    docstring_coverage: float | None = None
    annotation_coverage: float | None = None
    bare_excepts: int = 0
    broad_excepts: int = 0
    global_statements: int = 0
    long_lines: int = 0
    smells: dict[str, int] = field(default_factory=dict)
    security_hits: dict[str, int] = field(default_factory=dict)
    security_total: int = 0
    bandit_available: bool = False
    bandit_high: int | None = None
    bandit_medium: int | None = None
    bandit_low: int | None = None
    ruff_available: bool = False
    ruff_violations: int | None = None
    ruff_by_code: dict[str, int] = field(default_factory=dict)
    duplication_ratio: float = 0.0
    duplicated_lines: int = 0
    dependencies: list[str] = field(default_factory=list)
    n_dependencies: int = 0
    public_symbols: int = 0
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    structure: Any = None  # StructureMetrics; flattened into as_dict()

    def as_dict(self, include_files: bool = False) -> dict[str, Any]:
        d = dict(self.__dict__)
        if not include_files:
            d.pop("files", None)
        struct = d.pop("structure", None)
        if struct is not None:
            d.update(struct.as_dict())
        return d


def iter_source_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for path in sorted(Path(root).rglob("*")):
        if not path.is_file() or path.suffix not in SOURCE_EXT:
            continue
        if any(part in IGNORE_DIRS for part in path.relative_to(root).parts):
            continue
        out.append(path)
    return out


def is_test_path(rel: str) -> bool:
    return bool(TEST_PATH.search(rel))


def _normalise_line(line: str) -> str:
    line = line.strip()
    if not line or line.startswith(("#", "//", "/*", "*", "*/")):
        return ""
    return re.sub(r"\s+", " ", line)


def duplication(files: dict[str, list[str]], window: int = DUP_WINDOW) -> tuple[int, int]:
    """Return (duplicated_code_lines, total_code_lines) using normalised line windows."""
    windows: Counter[tuple[str, ...]] = Counter()
    per_file: dict[str, list[tuple[str, ...]]] = {}
    total = 0
    for name, lines in files.items():
        norm = [n for n in (_normalise_line(ln) for ln in lines) if n]
        total += len(norm)
        ws = [tuple(norm[i:i + window]) for i in range(max(0, len(norm) - window + 1))]
        per_file[name] = ws
        windows.update(set(ws))  # count each window once per file ...
    # ... but also catch repeats inside one file
    for ws in per_file.values():
        inner = Counter(ws)
        for w, c in inner.items():
            if c > 1:
                windows[w] += c - 1
    dup_lines = 0
    for ws in per_file.values():
        marked = [False] * (len(ws) + window - 1)
        for i, w in enumerate(ws):
            if windows[w] > 1:
                for k in range(i, i + window):
                    marked[k] = True
        dup_lines += sum(marked)
    return dup_lines, total


class _PyVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.functions: list[FunctionInfo] = []
        self.classes = 0
        self.bare_excepts = 0
        self.broad_excepts = 0
        self.globals = 0
        self.public_symbols = 0
        self._depth = 0

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.classes += 1
        if not node.name.startswith("_"):
            self.public_symbols += 1
        self.generic_visit(node)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if not node.name.startswith("_") and self._depth == 0:
            self.public_symbols += 1
        args = node.args
        params = len(args.args) + len(args.posonlyargs) + len(args.kwonlyargs) + bool(args.vararg) + bool(args.kwarg)
        annotated = all(a.annotation is not None for a in [*args.args, *args.posonlyargs, *args.kwonlyargs] if a.arg not in {"self", "cls"}) and (node.returns is not None)
        lines = (node.end_lineno or node.lineno) - node.lineno + 1
        self.functions.append(FunctionInfo(
            name=node.name, lines=lines, params=params, complexity=_cyclomatic(node),
            nesting=_max_nesting(node), has_docstring=ast.get_docstring(node) is not None,
            annotated=annotated,
        ))
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self.bare_excepts += 1
        elif isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}:
            self.broad_excepts += 1
        self.generic_visit(node)

    def visit_Global(self, node: ast.Global) -> None:
        self.globals += 1


def _cyclomatic(node: ast.AST) -> int:
    count = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.Assert, ast.IfExp)):
            count += 1
        elif isinstance(child, ast.BoolOp):
            count += len(child.values) - 1
        elif isinstance(child, ast.comprehension):
            count += 1 + len(child.ifs)
        elif isinstance(child, ast.Match):
            count += len(child.cases)
    return count


def _max_nesting(node: ast.AST) -> int:
    best = 0

    def walk(n: ast.AST, depth: int) -> None:
        nonlocal best
        for child in ast.iter_child_nodes(n):
            if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.Match)):
                best = max(best, depth + 1)
                walk(child, depth + 1)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                walk(child, depth)
            else:
                walk(child, depth)

    walk(node, 0)
    return best


def _comment_lines_py(text: str) -> int:
    count = 0
    try:
        for tok in tokenize.generate_tokens(StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                count += 1
    except (tokenize.TokenError, SyntaxError, IndentationError):
        count = sum(1 for ln in text.splitlines() if ln.strip().startswith("#"))
    return count


def analyse_python_file(text: str) -> dict[str, Any]:
    info: dict[str, Any] = {"language": "python", "parse_error": False}
    lines = text.splitlines()
    info["loc"] = len(lines)
    info["sloc"] = sum(1 for ln in lines if ln.strip() and not ln.strip().startswith("#"))
    info["comment_lines"] = _comment_lines_py(text)
    info["long_lines"] = sum(1 for ln in lines if len(ln) > 100)
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        info["parse_error"] = True
        info["functions"] = []
        return info
    v = _PyVisitor()
    v.visit(tree)
    info["functions"] = [f.__dict__ for f in v.functions]
    info["classes"] = v.classes
    info["bare_excepts"] = v.bare_excepts
    info["broad_excepts"] = v.broad_excepts
    info["global_statements"] = v.globals
    info["public_symbols"] = v.public_symbols
    info["n_test_functions"] = sum(1 for f in v.functions if f.name.startswith("test"))
    try:
        from radon.metrics import h_visit, mi_visit

        info["mi"] = mi_visit(text, multi=True)
        h = h_visit(text).total
        info["halstead"] = {"volume": h.volume, "difficulty": h.difficulty, "effort": h.effort}
    except Exception:  # radon missing or crashed on exotic syntax
        info["mi"] = None
        info["halstead"] = None
    return info


def analyse_other_file(path: Path, text: str) -> dict[str, Any]:
    lines = text.splitlines()
    info: dict[str, Any] = {"language": path.suffix.lstrip("."), "loc": len(lines),
                            "sloc": sum(1 for ln in lines if _normalise_line(ln)),
                            "comment_lines": sum(1 for ln in lines if ln.strip().startswith(("//", "#", "/*", "*"))),
                            "long_lines": sum(1 for ln in lines if len(ln) > 100), "functions": [], "classes": 0,
                            "mi": None, "halstead": None}
    try:
        import lizard

        res = lizard.analyze_file.analyze_source_code(str(path), text)
        info["functions"] = [
            {"name": f.name, "lines": f.length, "params": f.parameter_count, "complexity": f.cyclomatic_complexity,
             "nesting": getattr(f, "max_nesting_depth", 0) or 0, "has_docstring": False, "annotated": False}
            for f in res.function_list
        ]
        info["n_test_functions"] = sum(1 for f in res.function_list if "test" in f.name.lower())
    except Exception:
        info["n_test_functions"] = 0
    return info


def _run_ruff(root: Path) -> tuple[int | None, dict[str, int]]:
    exe = shutil.which("ruff")
    if not exe:
        return None, {}
    try:
        proc = subprocess.run([exe, "check", "--output-format", "json", "--no-cache", "--select", "E,F,W,B,UP,SIM,N,C90", "--exit-zero", "."],
                              cwd=root, capture_output=True, text=True, timeout=300)
        data = json.loads(proc.stdout or "[]")
    except Exception:
        return None, {}
    data = [d for d in data if not is_test_path(str(d.get("filename", "")).replace(str(root), ""))]
    return len(data), dict(Counter(d.get("code", "?") for d in data))


def _run_bandit(root: Path) -> dict[str, int] | None:
    exe = shutil.which("bandit")
    if not exe:
        return None
    try:
        proc = subprocess.run([exe, "-q", "-r", "-f", "json", "-x", "tests,test,.venv,node_modules", "."],
                              cwd=root, capture_output=True, text=True, timeout=600)
        data = json.loads(proc.stdout or "{}")
    except Exception:
        return None
    sev = Counter(r.get("issue_severity", "").lower() for r in data.get("results", []))
    return {"high": sev.get("high", 0), "medium": sev.get("medium", 0), "low": sev.get("low", 0)}


def _dependencies(root: Path) -> list[str]:
    deps: set[str] = set()
    pp = root / "pyproject.toml"
    if pp.exists():
        try:
            import tomllib

            data = tomllib.loads(pp.read_text())
            for d in data.get("project", {}).get("dependencies", []) or []:
                deps.add(re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0].strip().lower())
            for extra in (data.get("project", {}).get("optional-dependencies", {}) or {}).values():
                for d in extra:
                    deps.add(re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0].strip().lower())
        except Exception:
            pass
    for req in root.glob("requirements*.txt"):
        for line in req.read_text(errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith(("#", "-")):
                deps.add(re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].strip().lower())
    pkg = root / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text())
            deps.update((data.get("dependencies") or {}).keys())
        except Exception:
            pass
    return sorted(d for d in deps if d)


def compute(root: Path, *, run_tools: bool = True) -> CodeMetrics:
    root = Path(root)
    m = CodeMetrics()
    if not root.is_dir():
        return m
    m.available = True
    per_file_lines: dict[str, list[str]] = {}
    functions: list[dict[str, Any]] = []
    mi_weighted: list[tuple[float, int]] = []
    hal = {"volume": 0.0, "difficulty": 0.0, "effort": 0.0}
    hal_seen = False
    smells: Counter[str] = Counter()
    security: Counter[str] = Counter()
    langs: Counter[str] = Counter()
    py_sources: dict[str, str] = {}
    py_tests: dict[str, str] = {}
    for path in iter_source_files(root):
        rel = str(path.relative_to(root))
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        info = analyse_python_file(text) if path.suffix == ".py" else analyse_other_file(path, text)
        info["path"] = rel
        info["is_test"] = is_test_path(rel)
        m.files[rel] = {k: v for k, v in info.items() if k not in {"functions"}}
        m.files[rel]["n_functions"] = len(info.get("functions", []))
        if info["is_test"]:
            m.n_test_files += 1
            m.test_sloc += info["sloc"]
            m.n_test_functions += info.get("n_test_functions", 0)
            if path.suffix == ".py":
                py_tests[rel] = text
            continue
        if path.suffix == ".py" and not info.get("parse_error"):
            py_sources[rel] = text
        langs[info["language"]] += 1
        m.n_source_files += 1
        m.loc += info["loc"]
        m.sloc += info["sloc"]
        m.comment_lines += info["comment_lines"]
        m.long_lines += info["long_lines"]
        m.n_classes += info.get("classes", 0) or 0
        m.bare_excepts += info.get("bare_excepts", 0) or 0
        m.broad_excepts += info.get("broad_excepts", 0) or 0
        m.global_statements += info.get("global_statements", 0) or 0
        m.public_symbols += info.get("public_symbols", 0) or 0
        functions.extend(info.get("functions", []))
        if info.get("mi") is not None:
            mi_weighted.append((info["mi"], max(1, info["sloc"])))
        if info.get("halstead"):
            hal_seen = True
            for k in hal:
                hal[k] += info["halstead"][k] or 0
        per_file_lines[rel] = text.splitlines()
        for name, pat in SMELL_PATTERNS.items():
            smells[name] += len(pat.findall(text))
        for name, pat in SECURITY_PATTERNS.items():
            security[name] += len(pat.findall(text))
    m.language_counts = dict(langs)
    m.comment_ratio = (m.comment_lines / m.sloc) if m.sloc else 0.0
    m.test_to_code_ratio = (m.test_sloc / m.sloc) if m.sloc else 0.0
    m.n_functions = len(functions)
    if functions:
        ccs = [f["complexity"] for f in functions]
        m.cc_mean = sum(ccs) / len(ccs)
        m.cc_max = max(ccs)
        m.cc_total = sum(ccs)
        m.pct_functions_cc_gt_10 = sum(1 for c in ccs if c > 10) / len(ccs)
        lens = [f["lines"] for f in functions]
        m.function_length_mean = sum(lens) / len(lens)
        m.function_length_max = max(lens)
        m.long_functions = sum(1 for ln in lens if ln > 50)
        m.params_max = max(f["params"] for f in functions)
        m.nesting_max = max(f["nesting"] for f in functions)
        py_funcs = [f for f in functions if "has_docstring" in f]
        if py_funcs and any(f.get("name") for f in py_funcs):
            public = [f for f in py_funcs if not str(f["name"]).startswith("_")]
            if public:
                m.docstring_coverage = sum(1 for f in public if f["has_docstring"]) / len(public)
                m.annotation_coverage = sum(1 for f in public if f["annotated"]) / len(public)
    if mi_weighted:
        m.mi_mean = sum(mi * w for mi, w in mi_weighted) / sum(w for _, w in mi_weighted)
        m.mi_min = min(mi for mi, _ in mi_weighted)
    if hal_seen:
        m.halstead_volume, m.halstead_difficulty, m.halstead_effort = hal["volume"], hal["difficulty"], hal["effort"]
    m.smells = dict(smells)
    m.security_hits = dict(security)
    m.security_total = sum(security.values())
    dup, total = duplication(per_file_lines)
    m.duplicated_lines = dup
    m.duplication_ratio = (dup / total) if total else 0.0
    m.dependencies = _dependencies(root)
    m.n_dependencies = len(m.dependencies)
    from . import structure as structure_metrics

    m.structure = structure_metrics.compute(py_sources, py_tests, sloc=m.sloc)
    if run_tools:
        n, by_code = _run_ruff(root)
        m.ruff_available = n is not None
        m.ruff_violations, m.ruff_by_code = n, by_code
        bandit = _run_bandit(root)
        m.bandit_available = bandit is not None
        if bandit:
            m.bandit_high, m.bandit_medium, m.bandit_low = bandit["high"], bandit["medium"], bandit["low"]
    return m
