"""Seeded behavioural defects: one-change mutants of the reference that the hidden suite cannot tell from it.

For each chain and step the reference package is rebuilt (environment/repo plus the solution files of every step up
to this one) and every one-change mutant of its source is generated with the usual mutation operators:

    cmp_boundary   <  <-> <=,  >  <-> >=
    cmp_negate     == <-> !=,  in <-> not in,  is <-> is not,  < <-> >=,  > <-> <=
    arith          +  <-> -,   *  <-> /
    bool_swap      and <-> or
    bool_drop      one operand of an and/or removed (a validation clause dropped)
    not_drop       `not x` -> `x`
    neg_drop       `-x` -> `x`
    const          a number n -> n + 1 and n - 1; True <-> False
    cond_true/false  the test of an `if` or conditional expression replaced by a constant
    stmt_drop      a call statement, an augmented assignment, `continue` or `break` replaced by `pass`
    call_swap      min <-> max

Each mutant is run against the hidden suites of the step (current and earlier, strict). The ones that pass
("survivors") are defects the benchmark's own outcome cannot see. They are written to build/seeded/mutants/ and
listed in a CSV; `seeded_measures.py` reads every other measure on them. Whether a survivor changes behaviour the
instruction fixes (or is equivalent to the reference) is not decided here.

    uv run python scripts/seeded/mutate.py --out analysis/seeded/mutants.csv
    uv run python scripts/seeded/mutate.py --chain gridcalc --out analysis/seeded/mutants_gridcalc.csv
    uv run python scripts/seeded/mutate.py --chain jpatch --out analysis/seeded/mutants_jpatch.csv
    uv run python scripts/seeded/mutate.py --chain cronspec --out analysis/seeded/mutants_cronspec.csv
    uv run python scripts/seeded/mutate.py --chain txnledger --out analysis/seeded/mutants_txnledger.csv   (all four steps; `audit` added 2026-11-24)
"""
from __future__ import annotations

import argparse
import ast
import copy
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
STEPS = {"ratelimit": ["bucket", "keyed", "hardening"], "txnledger": ["core", "currency", "persistence", "audit"],
         "gridcalc": ["formulas", "recalc", "restructure"], "jpatch": ["apply", "diff", "merge", "sequences"],
         "cronspec": ["parse", "schedule", "zones"]}
PACKAGE = {"ratelimit": "ratelimit", "txnledger": "ledger", "gridcalc": "gridcalc", "jpatch": "jpatch", "cronspec": "cronspec"}
BUILD = ROOT / "build/seeded"

CMP_BOUNDARY = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
CMP_NEGATE = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot,
              ast.IsNot: ast.Is, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt}
ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}


def reference(chain: str, step: str, dst: Path) -> Path:
    """The reference workspace after `step`: the skeleton plus the solution files of every step up to it."""
    chain_dir = ROOT / "tasks/chains" / chain
    shutil.copytree(chain_dir / "environment/repo", dst, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    for s in STEPS[chain][: STEPS[chain].index(step) + 1]:
        shutil.copytree(chain_dir / "steps" / s / "solution/files", dst, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _skip_ids(tree: ast.AST) -> set[int]:
    """Nodes that are not code under test: annotations, docstrings, f-strings, raise messages, __all__."""
    skip: set[int] = set()

    def mark(node):
        for n in ast.walk(node):
            skip.add(id(n))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for a in [*node.args.args, *node.args.kwonlyargs, *node.args.posonlyargs, node.args.vararg, node.args.kwarg]:
                if a is not None and a.annotation is not None:
                    mark(a.annotation)
            if node.returns is not None:
                mark(node.returns)
        if isinstance(node, ast.AnnAssign):
            mark(node.annotation)
        if isinstance(node, (ast.JoinedStr, ast.Raise)):
            mark(node)
            if isinstance(node, ast.Raise):
                skip.discard(id(node))
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            mark(node)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                mark(first)
    return skip


def sites(tree: ast.AST) -> list[tuple[int, str, object]]:
    """(index of the node in ast.walk order, operator, detail) for every one-change mutant."""
    skip = _skip_ids(tree)
    out = []
    for i, node in enumerate(ast.walk(tree)):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Compare):
            for k, op in enumerate(node.ops):
                if type(op) in CMP_BOUNDARY:
                    out.append((i, "cmp_boundary", k))
                if type(op) in CMP_NEGATE:
                    out.append((i, "cmp_negate", k))
        elif isinstance(node, ast.BinOp) and type(node.op) in ARITH:
            out.append((i, "arith", None))
        elif isinstance(node, ast.BoolOp):
            out.append((i, "bool_swap", None))
            out += [(i, "bool_drop", k) for k in range(len(node.values))]
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            out.append((i, "not_drop", None))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and not isinstance(node.operand, ast.Constant):
            out.append((i, "neg_drop", None))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            out.append((i, "const", not node.value))
        elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            out += [(i, "const", node.value + 1), (i, "const", node.value - 1)]
        elif isinstance(node, (ast.If, ast.IfExp)):
            out += [(i, "cond_true", None), (i, "cond_false", None)]
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            out.append((i, "stmt_drop", None))
        elif isinstance(node, (ast.AugAssign, ast.Continue, ast.Break)):
            out.append((i, "stmt_drop", None))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("min", "max"):
            out.append((i, "call_swap", None))
    return out


def mutate(tree: ast.AST, index: int, operator: str, detail) -> tuple[ast.AST, int, str, str]:
    """A copy of `tree` with one change; also the line and the source of the changed node before and after."""
    tree = copy.deepcopy(tree)
    target = list(ast.walk(tree))[index]
    before, line = ast.unparse(target), getattr(target, "lineno", 0)

    class Swap(ast.NodeTransformer):
        def visit(self, node):
            if node is not target:
                return self.generic_visit(node)
            if operator == "cmp_boundary":
                node.ops[detail] = CMP_BOUNDARY[type(node.ops[detail])]()
            elif operator == "cmp_negate":
                node.ops[detail] = CMP_NEGATE[type(node.ops[detail])]()
            elif operator == "arith":
                node.op = ARITH[type(node.op)]()
            elif operator == "bool_swap":
                node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            elif operator == "bool_drop":
                rest = [v for k, v in enumerate(node.values) if k != detail]
                return rest[0] if len(rest) == 1 else ast.BoolOp(op=node.op, values=rest)
            elif operator in ("not_drop", "neg_drop"):
                return node.operand
            elif operator == "const":
                node.value = detail
            elif operator in ("cond_true", "cond_false"):
                node.test = ast.Constant(value=operator == "cond_true")
            elif operator == "stmt_drop":
                return ast.Pass()
            elif operator == "call_swap":
                node.func.id = "max" if node.func.id == "min" else "min"
            return node
    new = ast.fix_missing_locations(Swap().visit(tree))
    after = "pass" if operator == "stmt_drop" else None
    if after is None:
        # the changed node is `target` itself unless it was replaced; show the smallest enclosing statement instead
        after = ast.unparse(target) if operator not in ("bool_drop", "not_drop", "neg_drop") else f"[{operator} {detail if detail is not None else ''}]".replace(" ]", "]")
    return new, line, before, after


def hidden(chain: str, step: str, workspace: Path) -> bool:
    """True if the hidden suites of `step` and of every earlier step pass on `workspace`."""
    suites = ROOT / "tasks/chains" / chain / "tests/suites"
    env = {**os.environ, "PYTHONPATH": str(workspace), "PYTHONDONTWRITEBYTECODE": "1"}
    for s in STEPS[chain][: STEPS[chain].index(step) + 1]:
        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "junit.xml"
            try:
                subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"--junitxml={xml}", str(suites / s)],
                               cwd=workspace, capture_output=True, text=True, timeout=120, env=env)
                ts = next(ET.parse(xml).getroot().iter("testsuite"))
            except Exception:  # noqa: BLE001 - a hang or a crash kills the mutant
                return False
            if int(ts.get("failures", 0)) + int(ts.get("errors", 0)) or not int(ts.get("tests", 0)):
                return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--chain", action="append", choices=list(STEPS), help="only these chains (default: ratelimit and txnledger)")
    ap.add_argument("--reference-only", action="store_true", help="rebuild the reference workspaces and stop")
    args = ap.parse_args()
    chains = {c: STEPS[c] for c in (args.chain or ["ratelimit", "txnledger"])}
    jobs = []
    for chain, steps in chains.items():
        if not args.reference_only:
            shutil.rmtree(BUILD / "mutants" / chain, ignore_errors=True)
        shutil.rmtree(BUILD / "reference" / chain, ignore_errors=True)
        for step in steps:
            ref = reference(chain, step, BUILD / "reference" / chain / step)
            assert hidden(chain, step, ref), f"the reference fails its own hidden suite: {chain}/{step}"
            n = 0
            for path in sorted((ref / PACKAGE[chain]).glob("*.py")):
                tree = ast.parse(path.read_text())
                for index, operator, detail in sites(tree):
                    n += 1
                    jobs.append((chain, step, f"m{n:03d}", path.relative_to(ref), tree, index, operator, detail))
    if args.reference_only:
        return

    def one(job) -> dict:
        chain, step, mid, rel, tree, index, operator, detail = job
        new, line, before, after = mutate(tree, index, operator, detail)
        row = {"chain": chain, "step": step, "id": mid, "file": str(rel), "line": line, "operator": operator,
               "detail": "" if detail is None else detail, "before": before, "after": after}
        try:
            source = ast.unparse(new) + "\n"
            compile(source, str(rel), "exec")
        except Exception:  # noqa: BLE001
            return {**row, "hidden_pass": False}
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            shutil.copytree(BUILD / "reference" / chain / step, ws)
            (ws / rel).write_text(source)
            row["hidden_pass"] = hidden(chain, step, ws)
            if row["hidden_pass"]:
                shutil.copytree(ws, BUILD / "mutants" / chain / step / mid, ignore=shutil.ignore_patterns("__pycache__"))
        return row

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(one, jobs))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for chain, steps in chains.items():
        for step in steps:
            rs = [r for r in rows if r["chain"] == chain and r["step"] == step]
            print(f"{chain}/{step}: {len(rs)} mutants, {sum(r['hidden_pass'] for r in rs)} pass the hidden suite")


if __name__ == "__main__":
    main()
