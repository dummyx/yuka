"""Design-level code metrics for Python workspaces.

These complement the classic size/complexity numbers in ``code.py`` with the signals the
maintainability literature (and ``docs/ideas.md`` §B) names as candidate predictors that
are *not* cyclomatic complexity:

* cognitive complexity (SonarSource's definition, approximated on the Python AST),
* class cohesion (LCOM4) and class size,
* module coupling (internal import fan-in/fan-out, import cycles, third-party imports),
* defensive density (raise/except/assert/isinstance per 100 SLOC) and swallowed exceptions,
* naming (identifier length, single-letter names, PEP 8 conformance, dictionary-word ratio),
* magic numbers,
* assertion density of the agent's own tests,
* module docstring coverage and largest file.

Everything is computed from source text alone; no tool has to be installed.
"""

from __future__ import annotations

import ast
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

SNAKE = re.compile(r"^_{0,2}[a-z][a-z0-9_]*_{0,2}$|^_{0,2}[A-Z][A-Z0-9_]*$")  # functions/variables, or CONSTANTS
CAPWORDS = re.compile(r"^_?[A-Z][A-Za-z0-9]*$")
WORD_SPLIT = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
ALLOWED_NUMBERS = {0, 1, 2, -1, 0.5, 10, 100, 1000}  # 0.0/1.0 compare equal to 0/1
# short identifiers that are conventional in Python code, so not counted as non-words
ABBREVIATIONS = {
    "id", "db", "io", "os", "str", "int", "len", "idx", "cfg", "ctx", "tmp", "src", "dst", "msg", "err", "num", "max",
    "min", "arg", "args", "kwargs", "env", "dir", "url", "uri", "api", "json", "utc", "iso", "uuid", "ts", "dt", "fn",
    "func", "obj", "val", "ret", "buf", "pos", "cur", "prev", "init", "repr", "cls", "self", "ms", "sec", "http",
    "csv", "sql", "py", "bool", "dict", "tuple", "iter", "async", "sync", "ns", "tz", "utf", "ok", "kw", "ptr",
    "txn", "acct", "amt", "param", "params", "attr", "attrs", "exc", "fs", "sz", "req", "resp", "auth",
}
GOD_CLASS_METHODS = 20
_DICT_PATHS = ("/usr/share/dict/words", "/usr/dict/words")
_dictionary: set[str] | None | bool = False  # False = not loaded yet


@dataclass
class StructureMetrics:
    cognitive_mean: float | None = None
    cognitive_max: int = 0
    cognitive_total: int = 0
    pct_functions_cognitive_gt_15: float = 0.0
    n_classes_measured: int = 0
    lcom4_mean: float | None = None
    lcom4_max: int = 0
    class_methods_max: int = 0
    god_classes: int = 0
    defensive_statements: int = 0
    defensive_density: float = 0.0
    swallowed_exceptions: int = 0
    identifier_count: int = 0
    identifier_length_mean: float | None = None
    single_letter_ratio: float | None = None
    naming_pep8_ratio: float | None = None
    dictionary_word_ratio: float | None = None
    magic_numbers: int = 0
    magic_number_density: float = 0.0
    n_modules: int = 0
    fan_out_mean: float | None = None
    fan_out_max: int = 0
    fan_in_max: int = 0
    import_cycles: int = 0
    n_third_party_imports: int = 0
    third_party_imports: list[str] = field(default_factory=list)
    module_docstring_coverage: float | None = None
    file_sloc_max: int = 0
    test_assertions: int = 0
    test_assert_density: float | None = None
    tests_without_assert: int = 0

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


# --- cognitive complexity -------------------------------------------------------------------

def cognitive_complexity(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """SonarSource cognitive complexity, approximated for Python.

    +1 for each ``if``/``elif``/``else``, loop, ``except``, conditional expression, ``match``,
    comprehension, boolean-operator sequence and recursive call; structures nested inside
    other structures (and inside nested functions/lambdas) add the current nesting level.
    """
    total = 0

    def seq(nodes: list[ast.AST], nesting: int) -> None:
        for n in nodes:
            node(n, nesting)

    def children(n: ast.AST, nesting: int) -> None:
        for c in ast.iter_child_nodes(n):
            node(c, nesting)

    def if_(n: ast.If, nesting: int, is_elif: bool) -> None:
        nonlocal total
        total += 1 if is_elif else 1 + nesting
        node(n.test, nesting)
        seq(n.body, nesting + 1)
        if len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If):
            if_(n.orelse[0], nesting, True)
        elif n.orelse:
            total += 1
            seq(n.orelse, nesting + 1)

    def node(n: ast.AST, nesting: int) -> None:
        nonlocal total
        if isinstance(n, ast.If):
            if_(n, nesting, False)
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.While)):
            total += 1 + nesting
            for c in ast.iter_child_nodes(n):
                if c in n.body or c in n.orelse:
                    continue
                node(c, nesting)
            seq(n.body, nesting + 1)
            if n.orelse:
                total += 1
                seq(n.orelse, nesting + 1)
        elif isinstance(n, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            seq(n.body, nesting)
            for h in n.handlers:
                total += 1 + nesting
                seq(h.body, nesting + 1)
            seq(n.orelse, nesting)
            seq(n.finalbody, nesting)
        elif isinstance(n, ast.IfExp):
            total += 1 + nesting
            node(n.test, nesting)
            node(n.body, nesting + 1)
            node(n.orelse, nesting + 1)
        elif isinstance(n, ast.BoolOp):
            total += 1
            for v in n.values:
                node(v, nesting)
        elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            total += 1 + nesting
            children(n, nesting + 1)
        elif isinstance(n, ast.Match):
            total += 1 + nesting
            node(n.subject, nesting)
            for case in n.cases:
                seq(case.body, nesting + 1)
        elif isinstance(n, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef)):
            children(n, nesting + 1)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == fn.name:
            total += 1
            children(n, nesting)
        else:
            children(n, nesting)

    seq(fn.body, 0)
    return total


# --- cohesion ---------------------------------------------------------------------------------

def lcom4(cls: ast.ClassDef) -> tuple[int, int]:
    """Return (LCOM4, number of methods): connected components among methods linked by shared
    instance attributes or by calling one another. 1 = cohesive; k = the class is really k classes."""
    methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    names = {m.name for m in methods}
    if len(methods) < 2:
        return (1 if methods else 0), len(methods)
    attrs: dict[str, set[str]] = {}
    calls: dict[str, set[str]] = {}
    for m in methods:
        self_name = m.args.args[0].arg if m.args.args else None
        used: set[str] = set()
        called: set[str] = set()
        for n in ast.walk(m):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == self_name:
                if n.attr in names:
                    called.add(n.attr)
                else:
                    used.add(n.attr)
        attrs[m.name], calls[m.name] = used, called
    parent = {m.name: m.name for m in methods}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        parent[find(a)] = find(b)

    by_attr: dict[str, list[str]] = defaultdict(list)
    for name, used in attrs.items():
        for a in used:
            by_attr[a].append(name)
    for group in by_attr.values():
        for other in group[1:]:
            union(group[0], other)
    for name, called in calls.items():
        for c in called:
            union(name, c)
    return len({find(m.name) for m in methods}), len(methods)


# --- naming -------------------------------------------------------------------------------------

def _load_dictionary() -> set[str] | None:
    global _dictionary
    if _dictionary is not False:
        return _dictionary  # type: ignore[return-value]
    _dictionary = None
    # YUKA_WORDLIST points at a word list on hosts without /usr/share/dict/words (e.g. TSUBAME)
    for p in (os.environ.get("YUKA_WORDLIST"), *_DICT_PATHS):
        if not p:
            continue
        path = Path(p)
        if path.is_file():
            try:
                _dictionary = {w.strip().lower() for w in path.read_text(errors="replace").splitlines() if len(w.strip()) >= 2}
            except OSError:
                continue
            break
    return _dictionary


def split_identifier(name: str) -> list[str]:
    return [w.lower() for w in WORD_SPLIT.findall(name) if not w.isdigit()]


def is_word(w: str, words: set[str]) -> bool:
    """Dictionary lookup tolerant of plain English inflections (word lists such as web2 lack them)."""
    if w in words or w in ABBREVIATIONS:
        return True
    for suffix, stems in (("s", ("",)), ("es", ("", "e")), ("ies", ("y",)), ("ing", ("", "e")), ("ed", ("", "e")), ("er", ("", "e")), ("ly", ("",))):
        if w.endswith(suffix) and len(w) > len(suffix) + 2:
            root = w[: -len(suffix)]
            if any(root + st in words for st in stems):
                return True
    return False


class _NamingVisitor(ast.NodeVisitor):
    """Collect identifiers the code *defines* (not uses) with their kind."""

    def __init__(self) -> None:
        self.names: list[tuple[str, str]] = []  # (name, kind in {function, class, variable, argument})
        self.loop_vars: set[str] = set()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.names.append((node.name, "function"))
        for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
            if a.arg not in {"self", "cls"}:
                self.names.append((a.arg, "argument"))
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.names.append((node.name, "class"))
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Store):
            self.names.append((node.id, "variable"))

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if isinstance(node.ctx, ast.Store) and isinstance(node.value, ast.Name) and node.value.id == "self":
            self.names.append((node.attr, "variable"))
        self.generic_visit(node)

    def _targets(self, target: ast.AST) -> None:
        for n in ast.walk(target):
            if isinstance(n, ast.Name):
                self.loop_vars.add(n.id)

    def visit_For(self, node: ast.For) -> None:
        self._targets(node.target)
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self._targets(node.target)
        self.generic_visit(node)


# --- defensive code, magic numbers, swallowed exceptions ------------------------------------

def _is_swallowed(handler: ast.ExceptHandler) -> bool:
    for stmt in handler.body:
        if isinstance(stmt, ast.Pass) or isinstance(stmt, ast.Continue):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue  # `...` or a bare string
        if isinstance(stmt, ast.Return) and (stmt.value is None or isinstance(stmt.value, ast.Constant)):
            continue
        return False
    return True


def _magic_numbers(tree: ast.Module) -> int:
    allowed: set[int] = set()  # ids of Constant nodes that are not magic
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) and t.id.isupper() for t in n.targets):
            allowed.update(id(c) for c in ast.walk(n.value) if isinstance(c, ast.Constant))
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id.isupper() and n.value is not None:
            allowed.update(id(c) for c in ast.walk(n.value) if isinstance(c, ast.Constant))
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in [*n.args.defaults, *n.args.kw_defaults]:
                if d is not None:
                    allowed.update(id(c) for c in ast.walk(d) if isinstance(c, ast.Constant))
    count = 0
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and type(n.value) in {int, float} and id(n) not in allowed and n.value not in ALLOWED_NUMBERS:
            count += 1
    return count


# --- coupling -----------------------------------------------------------------------------------

def _module_name(rel: str) -> str:
    p = PurePosixPath(rel.replace("\\", "/"))
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _resolve_import(module: str, node: ast.Import | ast.ImportFrom) -> list[str]:
    targets: list[str] = []
    if isinstance(node, ast.Import):
        targets.extend(a.name for a in node.names)
        return targets
    base = node.module or ""
    if node.level:
        pkg = module.split(".")
        pkg = pkg[: max(0, len(pkg) - node.level)] if pkg else []
        base = ".".join([*pkg, base]) if base else ".".join(pkg)
    for a in node.names:
        targets.append(f"{base}.{a.name}" if base else a.name)
    return targets


def coupling(sources: dict[str, str]) -> dict[str, Any]:
    modules = {_module_name(rel): rel for rel in sources}
    internal_tops = {m.split(".")[0] for m in modules}
    edges: dict[str, set[str]] = {m: set() for m in modules}
    third: set[str] = set()
    stdlib = getattr(sys, "stdlib_module_names", set())
    for rel, text in sources.items():
        mod = _module_name(rel)
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for n in ast.walk(tree):
            if not isinstance(n, (ast.Import, ast.ImportFrom)):
                continue
            for target in _resolve_import(mod, n):
                hit = None
                cand = target
                while cand:
                    if cand in modules and cand != mod:
                        hit = cand
                        break
                    cand = cand.rpartition(".")[0]
                if hit:
                    edges[mod].add(hit)
                    continue
                top = target.split(".")[0]
                if top and top not in stdlib and top not in internal_tops and not (isinstance(n, ast.ImportFrom) and n.level):
                    third.add(top)
    fan_in: dict[str, int] = defaultdict(int)
    for dsts in edges.values():
        for d in dsts:
            fan_in[d] += 1
    # Tarjan SCC for import cycles
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    cycles = 0
    counter = 0

    def strong(v: str) -> None:
        nonlocal counter, cycles
        index[v] = low[v] = counter
        counter += 1
        stack.append(v)
        on_stack.add(v)
        for w in edges[v]:
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            size = 0
            while True:
                w = stack.pop()
                on_stack.discard(w)
                size += 1
                if w == v:
                    break
            if size > 1:
                cycles += 1

    for v in sorted(edges):
        if v not in index:
            strong(v)
    outs = [len(d) for d in edges.values()]
    return {
        "n_modules": len(modules),
        "fan_out_mean": (sum(outs) / len(outs)) if outs else None,
        "fan_out_max": max(outs) if outs else 0,
        "fan_in_max": max(fan_in.values()) if fan_in else 0,
        "import_cycles": cycles,
        "third_party_imports": sorted(third),
    }


# --- tests ----------------------------------------------------------------------------------------

def _is_assertion(n: ast.AST) -> bool:
    if isinstance(n, ast.Assert):
        return True
    if isinstance(n, ast.Call):
        f = n.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        # `with pytest.raises(...)` is counted through its Call node
        return name.startswith("assert") or name in {"raises", "warns", "approx"}
    return False


def test_assertions(tests: dict[str, str]) -> tuple[int, int, int]:
    """Return (assertions, test functions, test functions without any assertion)."""
    assertions = n_tests = without = 0
    for text in tests.values():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
                n_tests += 1
                k = sum(1 for c in ast.walk(n) if _is_assertion(c))
                assertions += k
                if k == 0:
                    without += 1
    return assertions, n_tests, without


# --- driver -----------------------------------------------------------------------------------

def compute(sources: dict[str, str], tests: dict[str, str] | None = None, *, sloc: int | None = None) -> StructureMetrics:
    """``sources``/``tests`` map workspace-relative paths of Python files to their text."""
    m = StructureMetrics()
    tests = tests or {}
    cognitive: list[int] = []
    lcoms: list[int] = []
    names: list[tuple[str, str]] = []
    loop_vars: set[str] = set()
    docstrings = 0
    n_modules_doc = 0
    total_sloc = 0
    for rel, text in sources.items():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        file_sloc = sum(1 for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#"))
        total_sloc += file_sloc
        m.file_sloc_max = max(m.file_sloc_max, file_sloc)
        if not rel.endswith("__init__.py") or file_sloc > 3:
            n_modules_doc += 1
            docstrings += ast.get_docstring(tree) is not None
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cognitive.append(cognitive_complexity(n))
            elif isinstance(n, ast.ClassDef):
                l4, n_methods = lcom4(n)
                m.class_methods_max = max(m.class_methods_max, n_methods)
                if n_methods > GOD_CLASS_METHODS:
                    m.god_classes += 1
                if n_methods >= 2:
                    lcoms.append(l4)
            elif isinstance(n, (ast.Raise, ast.Assert)):
                m.defensive_statements += 1
            elif isinstance(n, ast.ExceptHandler):
                m.defensive_statements += 1
                if _is_swallowed(n):
                    m.swallowed_exceptions += 1
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {"isinstance", "hasattr", "callable"}:
                m.defensive_statements += 1
        m.magic_numbers += _magic_numbers(tree)
        v = _NamingVisitor()
        v.visit(tree)
        names.extend(v.names)
        loop_vars |= v.loop_vars
    denom = (sloc if sloc else total_sloc) or 0
    if cognitive:
        m.cognitive_mean = sum(cognitive) / len(cognitive)
        m.cognitive_max = max(cognitive)
        m.cognitive_total = sum(cognitive)
        m.pct_functions_cognitive_gt_15 = sum(1 for c in cognitive if c > 15) / len(cognitive)
    if lcoms:
        m.n_classes_measured = len(lcoms)
        m.lcom4_mean = sum(lcoms) / len(lcoms)
        m.lcom4_max = max(lcoms)
    if denom:
        m.defensive_density = 100.0 * m.defensive_statements / denom
        m.magic_number_density = 100.0 * m.magic_numbers / denom
    ids = [(n, k) for n, k in names if n != "_" and not (n.startswith("__") and n.endswith("__"))]
    if ids:
        m.identifier_count = len(ids)
        m.identifier_length_mean = sum(len(n) for n, _ in ids) / len(ids)
        non_loop = [n for n, _ in ids if n not in loop_vars]
        m.single_letter_ratio = (sum(1 for n in non_loop if len(n) == 1) / len(non_loop)) if non_loop else 0.0
        ok = sum(1 for n, k in ids if (CAPWORDS.match(n) if k == "class" else SNAKE.match(n)))
        m.naming_pep8_ratio = ok / len(ids)
        words = _load_dictionary()
        if words is not None:
            parts = [w for n, _ in ids for w in split_identifier(n)]
            if parts:
                m.dictionary_word_ratio = sum(1 for w in parts if is_word(w, words)) / len(parts)
    if n_modules_doc:
        m.module_docstring_coverage = docstrings / n_modules_doc
    c = coupling(sources)
    m.n_modules, m.fan_out_mean, m.fan_out_max = c["n_modules"], c["fan_out_mean"], c["fan_out_max"]
    m.fan_in_max, m.import_cycles = c["fan_in_max"], c["import_cycles"]
    m.third_party_imports = c["third_party_imports"]
    m.n_third_party_imports = len(m.third_party_imports)
    a, n_t, without = test_assertions(tests)
    m.test_assertions, m.tests_without_assert = a, without
    m.test_assert_density = (a / n_t) if n_t else None
    return m
