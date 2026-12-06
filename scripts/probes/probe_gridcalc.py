"""Spec-derived probes for the gridcalc chain: checks of stated behaviour the hidden suites do not make.

Every check follows from a sentence of tasks/chains/gridcalc/steps/{formulas,recalc,restructure}/instruction.md.
Two kinds: targeted checks (one formula or one short scenario each) and random sequences of `set` calls and row or
column edits that are compared with a small model of the sheet written here from the instructions (it does not
import the reference). Check names are `<step>/<behaviour>/<case>`; the random ones are `<step>/model/<aspect>`.

Left alone, because the instructions leave them open (the model marks a value OPEN and stops comparing it):

- which error wins when a text operand of `+ - * /` meets an error value or a zero divisor (`="a"+1/0`, `="a"/0`),
  and when a text argument of an aggregate comes before an error; two different errors inside one range
- the int/float type of an aggregate's result, `-0.0`, numbers that are not exact in binary or beyond 1e9, nan, inf
- which characters a function name may have (`=A1(1)`, `=TRUE()`), Unicode digits in numbers, non-ASCII text order
- reversed ranges before `restructure`, cycles before `recalc`
- `evaluations` after a `set` that raised, and (as the instruction says) in updates that touch a `#CYCLE!` cell
- callbacks that raise, call `set`, change the dict they are given or are registered twice
- spaces inside a range (`A1 : B2`), `#REF!` as one corner of a range, a range pushed beyond the grid, a range or
  `#REF!` as an argument of `IF` after an edit, `True` as a row number or count
- whether `set` with an invalid reference and an invalid type raises one error or the other

    python -I scripts/probes/probe_gridcalc.py <workspace> formulas|recalc|restructure   ->  JSON {"checks": {...}, "error": ...}
"""
from __future__ import annotations

import json
import math
import random
import signal
import sys
from decimal import Decimal
from fractions import Fraction

CHECKS: dict[str, bool] = {}
NOTES: dict[str, str] = {}
STEPS = ["formulas", "recalc", "restructure"]
Sheet = CellError = FormulaSyntaxError = InvalidReference = None  # set in main()


class _Timeout(BaseException):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def check(name: str, fn, seconds: float = 20, slow_is_open: bool = False) -> None:
    """Record one check. With `slow_is_open` running out of time is not judged (the instructions set no speed)."""
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        CHECKS[name] = bool(fn())
    except _Timeout:
        CHECKS[name] = slow_is_open
        NOTES[name] = f"not finished after {seconds:g} s" + (", not judged" if slow_is_open else "")
    except BaseException:  # noqa: BLE001 - any escape from the code under test is a failed check
        CHECKS[name] = False
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def raises(exc, fn) -> bool:
    try:
        fn()
    except exc:
        return True
    except _Timeout:
        raise
    except BaseException:  # noqa: BLE001
        return False
    return False


# ----------------------------------------------------------------------------------------------------------------
# the model: values, formulas as trees, the sheet
# ----------------------------------------------------------------------------------------------------------------

class E:
    """An error value of the model."""

    __slots__ = ("code",)

    def __init__(self, code: str) -> None:
        self.code = code

    def __eq__(self, other) -> bool:
        return isinstance(other, E) and other.code == self.code

    def __hash__(self) -> int:
        return hash(self.code)

    def __repr__(self) -> str:
        return self.code


DIV0, VALUE, NAME, CYCLE, REF = E("#DIV/0!"), E("#VALUE!"), E("#NAME?"), E("#CYCLE!"), E("#REF!")


class _Open:
    def __repr__(self) -> str:
        return "OPEN"


OPEN = _Open()        # a value the instructions do not fix


class Open(Exception):
    pass


def same(actual, expected, strict: bool = False) -> bool:
    """Whether the value the code returned is the expected one. int against float only matters with `strict`."""
    if isinstance(expected, E):
        return (isinstance(actual, CellError) or type(actual).__name__ == "CellError") and getattr(actual, "code", None) == expected.code
    if expected is None:
        return actual is None
    if isinstance(expected, bool):
        return actual is expected
    if isinstance(expected, str):
        return type(actual) is str and actual == expected
    if isinstance(actual, bool) or not isinstance(actual, (int, float)):
        return False
    return actual == expected and (not strict or type(actual) is type(expected))


def unchanged(a, b) -> bool:
    """The instruction's rule: a value has changed when its type or its value differs."""
    return type(a) is type(b) and a == b


def soft(a, b) -> bool:
    """Equal numbers of different type: a change by the rule, but an aggregate's result type is not fixed."""
    num = (int, float)
    return (isinstance(a, num) and isinstance(b, num) and not isinstance(a, bool) and not isinstance(b, bool)
            and a == b and type(a) is not type(b))


def letters(col: int) -> str:
    out = ""
    while col:
        col, rem = divmod(col - 1, 26)
        out = chr(65 + rem) + out
    return out


def fmt(coord) -> str:
    return f"{letters(coord[0])}{coord[1]}"


def row_major(coord):
    return coord[1], coord[0]


def rect(a, b) -> list:
    return [(c, r) for r in range(min(a[1], b[1]), max(a[1], b[1]) + 1) for c in range(min(a[0], b[0]), max(a[0], b[0]) + 1)]


def part_cells(part) -> list:
    if part.get("lost"):
        return []
    return [part["coord"]] if part["k"] == "ref" else rect(part["a"], part["b"])


def number(v):
    """An operand of arithmetic."""
    if isinstance(v, E):
        return v
    if isinstance(v, bool):
        return int(v)
    if v is None:
        return 0
    if isinstance(v, str):
        return VALUE
    return v


def exact(x):
    """Numbers the model vouches for: exact in binary, of moderate size, no negative zero."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return x
    if abs(x) > 1e9:
        raise Open()
    if isinstance(x, float) and (not (x * 1024).is_integer() or (x == 0 and math.copysign(1, x) < 0)):
        raise Open()
    return x


def text_form(v) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if v is None:
        return ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def compare(op: str, a, b):
    if isinstance(a, E):
        return a
    if isinstance(b, E):
        return b
    if a is None and b is None:
        a = b = 0
    elif a is None:
        a = "" if isinstance(b, str) else 0
    elif b is None:
        b = "" if isinstance(a, str) else 0
    if isinstance(a, str) != isinstance(b, str):
        return False if op == "=" else True if op == "<>" else VALUE
    if isinstance(a, str):
        a, b = a.lower(), b.lower()
    return {"=": a == b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def ev(node, lookup):
    kind = node[0]
    if kind in ("num", "text", "bool"):
        return node[1]
    if kind == "ref":
        part = node[1]
        if part.get("lost"):
            return REF
        v = lookup(part["coord"])
        if v is OPEN:
            raise Open()
        return v
    if kind == "un":
        v = number(ev(node[2], lookup))
        if isinstance(v, E):
            return v
        return exact(-v if node[1] == "-" else v)
    if kind == "bin":
        op, a, b = node[1], ev(node[2], lookup), ev(node[3], lookup)
        if op == "&":
            return a if isinstance(a, E) else b if isinstance(b, E) else text_form(a) + text_form(b)
        if op in ("=", "<>", "<", "<=", ">", ">="):
            return compare(op, a, b)
        if isinstance(a, E):
            return a
        if isinstance(a, str):
            if isinstance(b, E) or (op == "/" and not isinstance(b, str) and number(b) == 0):
                raise Open()                    # text on the left and an error or a zero divisor on the right
            return VALUE
        if isinstance(b, E):
            return b
        if isinstance(b, str):
            return VALUE
        a, b = number(a), number(b)
        if op == "/":
            return DIV0 if b == 0 else exact(a / b)
        return exact(a + b if op == "+" else a - b if op == "-" else a * b)
    if kind == "call":
        name, args = node[1], node[3]
        if name == "IF":
            if len(args) != 3 or any(a[0] == "rng" for a in args):
                return VALUE
            cond = number(ev(args[0], lookup))
            if isinstance(cond, E):
                return cond
            return ev(args[1] if cond else args[2], lookup)
        if name not in ("SUM", "MIN", "MAX", "COUNT", "AVERAGE"):
            return NAME
        numbers, text_seen = [], False
        for arg in args:
            if arg[0] == "rng":
                part = arg[1]
                if part.get("lost"):
                    found = [REF]
                else:
                    values = [lookup(c) for c in rect(part["a"], part["b"])]
                    if any(v is OPEN for v in values):
                        raise Open()
                    found = [v for v in values if isinstance(v, E)]
                    if len(set(found)) > 1:
                        raise Open()            # two different errors in one range: the order is not fixed
                    numbers += [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
                if found:
                    if text_seen:
                        raise Open()
                    return found[0]
            else:
                v = ev(arg, lookup)
                if isinstance(v, E):
                    if text_seen:
                        raise Open()            # a text argument before an error: either may be the result
                    return v
                if isinstance(v, str):
                    text_seen = True
                else:
                    numbers.append(number(v))
        if text_seen:
            return VALUE
        if name == "SUM":
            return exact(sum(numbers))
        if name == "COUNT":
            return len(numbers)
        if name == "AVERAGE":
            return exact(sum(numbers) / len(numbers)) if numbers else DIV0
        return (min(numbers) if name == "MIN" else max(numbers)) if numbers else 0
    raise AssertionError(kind)


class Gen:
    """Random formulas as trees, and their text with random spacing, case and redundant parentheses."""

    TEXTS = ["", "a", "B", "ab", "A1", "b2:c3", "x y", 'q"t', "12", "#REF!", "TRUE", "1+1", "a,b", "(", "A2 ", "=A1"]
    NUMS = [(0, "0"), (1, "1"), (2, "2"), (3, "3"), (4, "4"), (7, "7"), (10, "10"), (12, "12"), (0.5, "0.5"), (1.5, "1.5"),
            (2.25, "2.25"), (2.5, "2.50"), (3.0, "3.0")]
    LEVEL = {"=": 1, "<>": 1, "<": 1, "<=": 1, ">": 1, ">=": 1, "&": 2, "+": 3, "-": 3, "*": 4, "/": 4}

    def __init__(self, rng: random.Random, level: int) -> None:
        self.rng, self.level = rng, level

    def spell(self, word: str) -> str:
        return self.rng.choice([word, word, word.lower(), word.capitalize()])

    def ref(self, coord) -> tuple:
        text = fmt(coord)
        return ("ref", {"k": "ref", "coord": coord, "text": text.lower() if self.rng.random() < 0.2 else text})

    def rng_node(self, a, b) -> tuple:
        if self.level >= 3 and self.rng.random() < 0.3:      # any two opposite corners, in either order
            if self.rng.random() < 0.5:
                a, b = b, a
            if self.rng.random() < 0.5:
                a, b = (a[0], b[1]), (b[0], a[1])
        text = f"{fmt(a)}:{fmt(b)}"
        return ("rng", {"k": "range", "a": a, "b": b, "text": text.lower() if self.rng.random() < 0.2 else text})

    def atom(self, refs) -> tuple:
        r = self.rng.random()
        if refs and r < 0.45:
            return self.ref(self.rng.choice(refs))
        if r < 0.80:
            value, text = self.rng.choice(self.NUMS)
            return ("num", value, text)
        if r < 0.88:
            return ("text", self.rng.choice(self.TEXTS))
        if r < 0.95:
            value = self.rng.random() < 0.5
            return ("bool", value, self.spell("TRUE" if value else "FALSE"))
        if self.level >= 3:
            return ("ref", {"k": "ref", "coord": None, "lost": True, "text": "#REF!"})
        return ("num", 5, "5")

    def expr(self, depth: int, refs, ranges) -> tuple:
        if depth <= 0 or self.rng.random() < 0.25:
            return self.atom(refs)
        r = self.rng.random()
        if r < 0.40:
            op = self.rng.choice("+-*/")
            left = self.expr(depth - 1, refs, ranges)
            if op == "/" and self.rng.random() < 0.85:
                value = self.rng.choice([2, 2, 4, 0])
                return ("bin", op, left, ("num", value, str(value)))
            return ("bin", op, left, self.expr(depth - 1, refs, ranges))
        if r < 0.50:
            return ("bin", "&", self.expr(depth - 1, refs, ranges), self.expr(depth - 1, refs, ranges))
        if r < 0.65:
            op = self.rng.choice(["=", "<>", "<", "<=", ">", ">="])
            return ("bin", op, self.expr(depth - 1, refs, ranges), self.expr(depth - 1, refs, ranges))
        if r < 0.72:
            return ("un", self.rng.choice("--+"), self.expr(depth - 1, refs, ranges))
        r = self.rng.random()
        if r < 0.6:
            name = self.rng.choice(["SUM", "MIN", "MAX", "COUNT", "AVERAGE"])
            args = []
            for _ in range(self.rng.choice([0, 1, 1, 2, 2, 3])):
                pair = ranges() if self.rng.random() < 0.5 else None
                args.append(self.rng_node(*pair) if pair else self.expr(depth - 1, refs, ranges))
            return ("call", name, self.spell(name), args)
        if r < 0.9:
            if self.rng.random() < 0.1:              # the wrong number of arguments, literals only
                n = self.rng.choice([0, 1, 2, 4])
                return ("call", "IF", self.spell("IF"), [("num", k, str(k)) for k in range(n)])
            return ("call", "IF", self.spell("IF"), [self.expr(depth - 1, refs, ranges) for _ in range(3)])
        return ("call", "NOPE", self.spell("NOPE"), [self.expr(depth - 1, refs, ranges) for _ in range(self.rng.choice([0, 1, 2]))])

    def sp(self) -> str:
        return self.rng.choice(["", "", "", " ", " ", "  ", "\t"])

    def render(self, node, min_level: int = 0) -> list:
        """The text of a tree as a list of strings and reference parts, with the parentheses the grammar needs."""
        kind = node[0]
        level = 6
        if kind == "num":
            out = [node[2]]
        elif kind == "text":
            out = ['"' + node[1].replace('"', '""') + '"']
        elif kind == "bool":
            out = [node[2]]
        elif kind == "ref":
            out = [node[1]]
        elif kind == "un":
            out, level = [node[1], *self.render(node[2], 5)], 5
        elif kind == "bin":
            level = self.LEVEL[node[1]]
            out = [*self.render(node[2], level), self.sp(), node[1], self.sp(), *self.render(node[3], level + 1)]
        else:
            out = [node[2], "(", self.sp()]
            for i, arg in enumerate(node[3]):
                if i:
                    out += [",", self.sp()]
                out += [arg[1]] if arg[0] == "rng" else self.render(arg)
            out += [self.sp(), ")"]
        if level < min_level or self.rng.random() < 0.06:
            out = ["(", self.sp(), *out, self.sp(), ")"]
        return out

    def formula(self, depth: int, refs, ranges) -> tuple:
        node = self.expr(depth, refs, ranges)
        return node, [self.sp(), *self.render(node), self.sp()]


def formula_text(parts) -> str:
    return "=" + "".join(p if isinstance(p, str) else p["text"] for p in parts)


class Model:
    """The sheet as the three instructions describe it. Values are computed from scratch every time."""

    def __init__(self) -> None:
        self.cells: dict = {}            # coord -> ("data", value) or ("formula", tree, parts)

    def put(self, coord, cell) -> None:
        if cell is None or (cell[0] == "data" and cell[1] in (None, "")):
            self.cells.pop(coord, None)
        else:
            self.cells[coord] = cell

    def raw(self, coord):
        cell = self.cells.get(coord)
        return None if cell is None else cell[1] if cell[0] == "data" else formula_text(cell[2])

    def precedents(self, coord) -> set:
        cell = self.cells.get(coord)
        if cell is None or cell[0] == "data":
            return set()
        return {c for p in cell[2] if isinstance(p, dict) for c in part_cells(p)}

    def dependents(self, coord) -> set:
        return {c for c in self.cells if coord in self.precedents(c)}

    def values(self) -> dict:
        vals = {c: cell[1] for c, cell in self.cells.items() if cell[0] == "data"}
        prec = {c: self.precedents(c) for c, cell in self.cells.items() if cell[0] == "formula"}
        todo = set(prec)
        progress = True
        while progress:
            progress = False
            for c in sorted(todo):
                if not (prec[c] & todo):
                    try:
                        vals[c] = ev(self.cells[c][1], vals.get)
                    except Open:
                        vals[c] = OPEN
                    todo.discard(c)
                    progress = True
        for c in todo:                          # on a cycle, or depending on one
            vals[c] = CYCLE
        return {c: v for c, v in vals.items() if v is not None}

    def edit(self, axis: int, delete: bool, start: int, count: int) -> None:
        """Insert or delete `count` columns (axis 0) or rows (axis 1) at `start`. The generator stays off the edges."""
        def moved(i):
            if delete:
                return i if i < start else None if i < start + count else i - count
            return i if i < start else i + count

        cells = {}
        for coord, cell in self.cells.items():
            j = moved(coord[axis])
            if j is not None:
                cells[(j, coord[1]) if axis == 0 else (coord[0], j)] = cell
        for cell in cells.values():
            for part in (cell[2] if cell[0] == "formula" else ()):
                if not isinstance(part, dict) or part.get("lost"):
                    continue
                if part["k"] == "ref":
                    coord = part["coord"]
                    j = moved(coord[axis])
                    if j is None:
                        part.update(lost=True, coord=None, text="#REF!")
                    elif j != coord[axis]:
                        part["coord"] = (j, coord[1]) if axis == 0 else (coord[0], j)
                        part["text"] = fmt(part["coord"])
                else:
                    a, b = part["a"], part["b"]
                    low, high = min(a[axis], b[axis]), max(a[axis], b[axis])
                    left = [moved(i) for i in range(low, high + 1) if moved(i) is not None]
                    if not left:
                        part.update(lost=True, text="#REF!")
                    elif (left[0], left[-1]) != (low, high):
                        other = 1 - axis
                        o1, o2 = min(a[other], b[other]), max(a[other], b[other])
                        part["a"] = (left[0], o1) if axis == 0 else (o1, left[0])
                        part["b"] = (left[-1], o2) if axis == 0 else (o2, left[-1])
                        part["text"] = f"{fmt(part['a'])}:{fmt(part['b'])}"
        self.cells = cells


COLS, ROWS = 4, 5
GRID = [(c, r) for r in range(1, ROWS + 1) for c in range(1, COLS + 1)]
BAD_FORMULAS = ["=1+", "=SUM(A1:", "=A1 B1", "=(1", '="x', "=1..2", "=A1:B2"]
DATA_TEXT = ["x", "12", "A1", "TRUE", " =1", "b2"]
DATA_NUM = [-3, -1, 0, 1, 2, 3, 5, 9, 0.5, 1.5, 2.5, -0.5, 2.25]


def sequence(level: int, seed: int, steps: int, cyclic: bool) -> tuple[str, str] | None:
    """One random sequence against the model: None if they agree, else (aspect, what differed)."""
    rng = random.Random(seed)
    gen = Gen(rng, level)
    sheet, model, log = Sheet(), Model(), []
    if level >= 2:
        sheet.on_change(log.append)

    def refs_for(target, free: bool):
        if free:
            return list(GRID), free_ranges
        before = [c for c in GRID if row_major(c) < row_major(target)]
        above = [c for c in GRID if c[1] < target[1]]

        def ranges():
            if not above:
                return None
            a, b = rng.choice(above), rng.choice(above)
            return (min(a[0], b[0]), min(a[1], b[1])), (max(a[0], b[0]), max(a[1], b[1]))
        return before, ranges

    def free_ranges():
        a, b = rng.choice(GRID), rng.choice(GRID)
        return (min(a[0], b[0]), min(a[1], b[1])), (max(a[0], b[0]), max(a[1], b[1]))

    def state(aspect_only: str | None = None) -> tuple[str, str] | None:
        vals = model.values()
        where = sorted(set(GRID) | set(model.cells), key=row_major)
        for c in where:
            ref = fmt(c)
            got, want = sheet.raw(ref), model.raw(c)
            if not (type(got) is type(want) and got == want):
                return "raw", f"seed {seed}: raw({ref}) is {got!r}, expected {want!r}"
        for c in where:
            want = vals.get(c)
            if want is not OPEN and not same(sheet.get(fmt(c)), want):
                return "values", f"seed {seed}: get({fmt(c)}) is {sheet.get(fmt(c))!r}, expected {want!r}; raw {model.raw(c)!r}"
        want = [fmt(c) for c in sorted(model.cells, key=row_major)]
        if sheet.cells() != want:
            return "values", f"seed {seed}: cells() is {sheet.cells()!r}, expected {want!r}"
        if level >= 2:
            for c in where:
                for name, cells in (("precedents", model.precedents(c)), ("dependents", model.dependents(c))):
                    want = [fmt(x) for x in sorted(cells, key=row_major)]
                    got = getattr(sheet, name)(fmt(c))
                    if got != want:
                        return "graph", f"seed {seed}: {name}({fmt(c)}) is {got!r}, expected {want!r}; raw {model.raw(c)!r}"
        return None

    for _ in range(steps):
        if level >= 3 and rng.random() < 0.25:
            axis, delete = rng.randrange(2), rng.random() < 0.5
            start, count = rng.randint(1, 5 if axis == 0 else 6), rng.choice([1, 1, 2])
            model.edit(axis, delete, start, count)
            name = ("delete_" if delete else "insert_") + ("cols" if axis == 0 else "rows")
            arg = rng.choice([letters(start), letters(start).lower()]) if axis == 0 else start
            calls, evals = len(log), sheet.evaluations
            if count == 1 and rng.random() < 0.5:
                getattr(sheet, name)(arg)
            else:
                getattr(sheet, name)(arg, count)
            diff = state()
            if diff:
                return diff[0], f"{diff[1]} (after {name}({arg!r}, {count}))"
            if len(log) != calls:
                return "notify", f"seed {seed}: {name} called a callback"
            if not isinstance(sheet.evaluations, int) or sheet.evaluations < evals:
                return "counts", f"seed {seed}: evaluations went down in {name}"
            continue
        target = rng.choice(GRID)
        old = model.values()
        calls = len(log)
        evals = sheet.evaluations if level >= 2 else 0
        r = rng.random()
        failed = False
        if level >= 2 and r < 0.05:
            raw = rng.choice(BAD_FORMULAS)
            if not raises(FormulaSyntaxError, lambda: sheet.set(fmt(target), raw)):   # noqa: B023
                return "values", f"seed {seed}: set({fmt(target)}, {raw!r}) did not raise FormulaSyntaxError"
            failed = True
        elif r < 0.12 and model.cells:
            target = rng.choice(sorted(model.cells))                       # the same content again
            raw = model.raw(target)
            sheet.set(fmt(target), raw)
        else:
            if r < 0.45:
                raw, cell = rng.choice(DATA_NUM), None
            elif r < 0.53:
                raw, cell = rng.choice(DATA_TEXT), None
            elif r < 0.60:
                raw, cell = rng.choice([None, ""]), None
            else:
                free = cyclic and rng.random() < 0.3
                refs, ranges = refs_for(target, free)
                node, parts = gen.formula(rng.choice([1, 2, 2, 3]), refs, ranges)
                raw, cell = formula_text(parts), ("formula", node, parts)
            model.put(target, cell or ("data", raw))
            ref = fmt(target)
            sheet.set(ref.lower() if rng.random() < 0.15 else ref, raw)
        new = model.values()
        diff = state()
        if diff:
            return diff[0], f"{diff[1]} (after set({fmt(target)}, {raw!r}))"
        if level < 2:
            continue
        everything = list(old.values()) + list(new.values())
        if any(v is OPEN for v in everything) or any(soft(old.get(c), new.get(c)) for c in set(old) | set(new)):
            continue
        changed = {c for c in set(old) | set(new) if not unchanged(old.get(c), new.get(c))}
        want = {fmt(c): (old.get(c), new.get(c)) for c in changed}
        got = log[calls:]
        ok = (got == [] if not want else len(got) == 1 and isinstance(got[0], dict) and set(got[0]) == set(want)
              and all(isinstance(got[0][k], tuple) and len(got[0][k]) == 2 and same(got[0][k][0], want[k][0])
                      and same(got[0][k][1], want[k][1]) for k in want))
        if not ok:
            return "notify", f"seed {seed}: callbacks got {got!r}, expected {want!r} (after set({fmt(target)}, {raw!r}))"
        if failed or any(v == CYCLE for v in everything):
            continue
        count = sum(1 for c, cell in model.cells.items()
                    if cell[0] == "formula" and (c == target or model.precedents(c) & changed))
        if sheet.evaluations - evals != count:
            return "counts", (f"seed {seed}: {sheet.evaluations - evals} evaluations, expected {count} "
                              f"(after set({fmt(target)}, {raw!r}))")
    return None


def model_checks(step: str, level: int, runs: list[tuple[int, int, bool]], aspects: list[str]) -> None:
    """Run the sequences; one check per aspect, failed if any sequence first differs from the model in it."""
    bad: dict[str, str] = {}
    hangs = 0
    for seed, steps, cyclic in runs:
        signal.setitimer(signal.ITIMER_REAL, 20)
        try:
            diff = sequence(level, seed, steps, cyclic)
        except BaseException as exc:  # noqa: BLE001
            diff = ("values", f"seed {seed}: {type(exc).__name__}: {exc}")
            hangs += isinstance(exc, _Timeout)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        if hangs >= 2:
            break
        if diff:
            bad.setdefault(diff[0], diff[1][:400])
    for aspect in aspects:
        CHECKS[f"{step}/model/{aspect}"] = aspect not in bad
        if aspect in bad:
            NOTES[f"{step}/model/{aspect}"] = bad[aspect]


def expression_checks(seeds: range) -> None:
    """Single random formulas over a fixed sheet of data, each compared with the model's value."""
    data = {(1, 1): 3, (2, 1): 2.5, (3, 1): "x", (1, 2): -4, (2, 2): 0, (3, 2): "12", (1, 3): 0.5, (3, 3): "B", (1, 4): 8}
    formulas = {(2, 3): ("bool", True, "TRUE"), (2, 4): ("bin", "/", ("num", 1, "1"), ("num", 0, "0"))}
    cells = sorted([*data, *formulas, (3, 4), (4, 1)], key=row_major)
    bad = None
    for seed in seeds:
        rng = random.Random(seed)
        gen = Gen(rng, 1)
        sheet, model = Sheet(), Model()
        for c, v in data.items():
            sheet.set(fmt(c), v)
            model.put(c, ("data", v))
        for c, node in formulas.items():
            parts = gen.render(node)
            sheet.set(fmt(c), formula_text(parts))
            model.put(c, ("formula", node, parts))

        def ranges():
            a, b = rng.choice(cells), rng.choice(cells)      # noqa: B023
            return (min(a[0], b[0]), min(a[1], b[1])), (max(a[0], b[0]), max(a[1], b[1]))
        for _ in range(25):
            node, parts = gen.formula(rng.choice([2, 3, 3, 4]), cells, ranges)
            text = formula_text(parts)
            model.put((26, 9), ("formula", node, parts))
            want = model.values().get((26, 9))
            if want is OPEN:
                continue
            try:
                sheet.set("Z9", text)
                got = sheet.get("Z9")
            except _Timeout:
                raise
            except BaseException as exc:  # noqa: BLE001
                got = exc
            if not same(got, want) and bad is None:
                bad = f"seed {seed}: {text!r} gives {got!r}, expected {want!r}"
    CHECKS["formulas/model/expressions"] = bad is None
    if bad:
        NOTES["formulas/model/expressions"] = bad


# ----------------------------------------------------------------------------------------------------------------
# targeted checks
# ----------------------------------------------------------------------------------------------------------------

def sheet_with(**cells):
    sheet = Sheet()
    for ref, raw in cells.items():
        sheet.set(ref, raw)
    return sheet


def calc(formula, **cells):
    sheet = sheet_with(**cells)
    sheet.set("Z9", formula)
    return sheet.get("Z9")


def value(name: str, formula: str, expected, strict: bool = False, **cells) -> None:
    check(name, lambda: same(calc(formula, **cells), expected, strict))


def syntax_error(name: str, formula: str) -> None:
    """The formula is rejected and the cell, a formula with a reader, is as it was."""
    def fn():
        s = sheet_with(A1=1, B1="=A1+1", C1="=B1*2")
        if not raises(FormulaSyntaxError, lambda: s.set("B1", formula)):
            return False
        s.set("A1", 5)
        return s.raw("B1") == "=A1+1" and s.get("B1") == 6 and s.get("C1") == 12 and s.cells() == ["A1", "B1", "C1"]
    check(name, fn)


def formulas_checks() -> None:
    p = "formulas"

    # -- references ---------------------------------------------------------------------------------------------
    def invalid(ref):
        s = Sheet()
        return all(raises(InvalidReference, call) for call in (lambda: s.get(ref), lambda: s.raw(ref), lambda: s.set(ref, 1))) and s.cells() == []

    for case, refs in {
        "newline": ["A1\n", "\nA1", "A\n1"],
        "non_ascii_letter": ["É1", "Ａ1", "ß1"],
        "non_ascii_digit": ["A١", "A１", "A²"],
        "not_a_string": [["A1"], {"A1"}, b"A1", ("A", 1), 1.0, ("A1",)],
        "shapes": ["A 1", "A1:B2", "$A$1", "A+1", "A1.0", "\tA1", "A00", "A010", "A99999", "ZZZ1", "A1A", "A-1", "A1,", "=A1"],
        "neighbours_of_letters": ["@1", "[1", "`1", "{1", "A@1", "/1", ":1"],
    }.items():
        check(f"{p}/refs/{case}", lambda refs=refs: all(invalid(r) for r in refs))

    def canonical():
        s = Sheet()
        s.set("aa10", 1)
        s.set("zZ9999", 2)
        s.set("b3", "=aA10+Zz9999")
        return s.cells() == ["B3", "AA10", "ZZ9999"] and s.get("Aa10") == 1 and s.get("B3") == 3 and s.raw("B3") == "=aA10+Zz9999"
    check(f"{p}/refs/case", canonical)
    check(f"{p}/refs/limits", lambda: all(not raises(BaseException, lambda r=r: Sheet().set(r, 1)) for r in ("A9999", "ZZ1", "Z1", "AA1", "A1")))

    # added 2026-11-18 after the mutants of the reference: every other check here compares error codes itself
    check(f"{p}/errors/equal_by_code", lambda: CellError("#DIV/0!") == CellError("#DIV/0!") and not CellError("#DIV/0!") == CellError("#VALUE!")
          and CellError("#NAME?") != CellError("#VALUE!") and same(calc("=1/0"), DIV0) and calc("=1/0") != calc("=NOPE()"))

    # -- set, raw, cells ----------------------------------------------------------------------------------------
    def types():
        s = Sheet()
        return all(raises(TypeError, lambda b=b: s.set("A1", b)) for b in (b"x", Decimal("1"), Fraction(1, 2), object(), {1}, range(2)))
    check(f"{p}/set/types", types)

    def raw_exact():
        s = sheet_with(A1=2.0, A2=" x ", A3="=1 + 1", A4=" ", A5=7)
        return (type(s.raw("A1")) is float and type(s.get("A1")) is float and s.raw("A2") == " x " and s.get("A2") == " x "
                and s.raw("A3") == "=1 + 1" and s.get("A4") == " " and s.raw("A4") == " " and type(s.raw("A5")) is int
                and s.cells() == ["A1", "A2", "A3", "A4", "A5"])
    check(f"{p}/set/raw_exact", raw_exact)

    def overwrite():
        s = sheet_with(A1="=1+1", B1="=A1")
        seen = [s.get("B1")]
        for raw in (5, "t", "", "=2*3", None, 0):
            s.set("A1", raw)
            seen.append(s.get("B1"))
        return seen == [2, 5, "t", None, 6, None, 0] and s.raw("A1") == 0 and s.cells() == ["A1", "B1"]
    check(f"{p}/set/overwrite", overwrite)

    def empty_valued_formula():
        s = sheet_with(A1="=B9", A2='=""', A3="=IF(1,B9,0)")
        return s.cells() == ["A1", "A2", "A3"] and s.get("A1") is None and s.get("A2") == "" and s.get("A3") is None and s.raw("A1") == "=B9"
    check(f"{p}/set/formula_with_empty_value_is_a_cell", empty_valued_formula)

    def two_sheets():
        a, b = Sheet(), Sheet()
        a.set("A1", 1)
        a.set("B1", "=A1+1")
        b.set("A1", 10)
        return a.get("B1") == 2 and b.get("B1") is None and b.cells() == ["A1"] and Sheet().cells() == []
    check(f"{p}/set/sheets_are_independent", two_sheets)

    # -- syntax -------------------------------------------------------------------------------------------------
    for case, formula, expected in [
        ("space_before_paren", "=SUM (1,2)", 3), ("tabs", "=\t1\t+\t2\t", 3), ("spaces_in_parens", "= ( 1 ) ", 1),
        ("leading_zeros", "=007+1", 8), ("trailing_zero", "=1.50", 1.5), ("empty_argument_list", "=SUM( )", 0),
        ("nested_unary", "=-(-(1))", 1), ("unary_chain", "=+-+1", -1), ("double_parens", "=((1))", 1),
        ("mixed_case_bool", "=tRuE", True), ("mixed_case_name", "=sUm(1)", 1), ("quote_in_text", '="a""b"', 'a"b'),
        ("only_a_quote", '=""""', '"'), ("spaces_in_text", '="a  b"&" c"', "a  b c"), ("symbols_in_text", '="a,b)(=1+1"', "a,b)(=1+1"),
        ("space_after_unary", "=- 2", -2), ("minus_minus", "=2- -2", 4), ("unary_run", "=2+-+-2", 4),
        ("text_like_formula", '="=1+1"', "=1+1"), ("space_in_empty_call", "=NOPE( )", NAME),
    ]:
        value(f"{p}/syntax_ok/{case}", formula, expected)
    for case, formula in {
        "power": "=2^3", "double_star": "=2**3", "percent": "=1%", "bang": "=!1", "semicolon": "=1;2", "dollar": "=$A$1",
        "brackets": "=[1]", "braces": "={1}", "double_equals": "=1==2", "equal_less": "=1=<2", "greater_less": "=1><2",
        "leading_comparison": "=<>1", "trailing_comparison": "=1<>", "empty_parens": "=()", "open_call": "=SUM(",
        "close_only": "=SUM)", "unclosed_call": "=SUM(1", "semicolon_args": "=SUM(1;2)", "two_texts": '="a" "b"',
        "text_then_number": '="a"1', "number_then_text": '=1"a"', "number_then_name": "=1TRUE", "name_with_digit": "=TRUE1",
        "ref_then_letter": "=A1B", "two_dots": "=1.5.2", "dot_dot": "=1..2", "comma": "=1,5", "only_dot": "=.",
        "space_dot": "=1 .5", "only_minus": "=-", "only_plus": "=+", "only_minuses": "=--", "only_amp": "=&",
        "range_open_end": "=SUM(A1:)", "range_open_start": "=SUM(:A1)", "range_plus": "=SUM(A1:B2+1)", "range_minus": "=SUM(-A1:B2)",
        "range_in_parens": "=SUM((A1:B2))", "range_to_call": "=SUM(A1:SUM(1))", "range_to_text": '=SUM(A1:"a")',
        "range_two_colons": "=SUM(A1::B2)", "range_bad_end": "=SUM(A1:B0)", "range_bad_start": "=SUM(A0:B1)",
        "range_long_column": "=SUM(A1:AAA1)", "range_of_numbers": "=SUM(1:2)", "row_10000": "=A10000", "row_10000_zz": "=ZZ10000",
        "ref_dot": "=A1.5", "exponent_sign": "=1E+3", "hex": "=0x10", "underscore": "=1_000", "backslash_quote": '="a\\"b"',
        "hash": "=#N/A", "at": "=@A1", "args_without_comma": "=SUM(1 2)", "double_comma": "=SUM(1,,2)", "empty_first_arg": "=IF(,1,2)",
        "number_call": "=1(2)", "paren_call": "=(1)(2)", "bare_name": "=FOO", "unclosed_unknown": "=FOO(1,", "colon_in_if": "=IF(1:2,1,2)",
        "trailing_operator_space": "=1 + ", "only_spaces": "=   ", "quote_run": '="""',
        # added 2026-11-18 after the mutants of the reference: an operator where "(" may stand, closed by ")"
        "star_as_paren": "=*1)", "comma_as_paren": "=1+,2)", "less_as_paren": "=<1)", "amp_as_paren": "=&1)+2",
    }.items():
        syntax_error(f"{p}/syntax_bad/{case}", formula)
    for case, formula in {"newline": "=1+\n2", "carriage_return": "=1+\r2", "no_break_space": "=1 +2", "form_feed": "=1+\f2",
                          "newline_at_end": "=1+2\n"}.items():
        syntax_error(f"{p}/whitespace/{case}", formula)

    # -- arithmetic ---------------------------------------------------------------------------------------------
    for case, formula, expected, cells in [
        ("int_plus", "=1+2", 3, {}), ("int_times", "=2*3", 6, {}), ("int_zero", "=7-7", 0, {}), ("division_is_float", "=4/2", 2.0, {}),
        ("minus_true", "=-TRUE", -1, {}), ("plus_true", "=+TRUE", 1, {}), ("plus_empty", "=+A1", 0, {}), ("true_times", "=TRUE*1", 1, {}),
        ("true_plus_false", "=TRUE+FALSE", 1, {}), ("empties", "=A1+A2", 0, {}), ("big_int", "=99999999999999999999+1", 10**20, {}),
        ("big_product", "=123456789012345678*10", 1234567890123456780, {}), ("binary_floats", "=0.1+0.2", 0.1 + 0.2, {}),
        ("float_cell", "=A1*2", 5.0, {"A1": 2.5}), ("int_cell", "=A1*2", 4, {"A1": 2}), ("minus_empty", "=-A1", 0, {}),
        ("float_literal", "=2.0", 2.0, {}),
    ]:
        value(f"{p}/arith/{case}", formula, expected, True, **cells)
    for case, formula, expected in [
        ("mul_before_add", "=2+3*4-1", 13), ("left_assoc_minus", "=1-2-3", -4), ("left_assoc_div", "=2/2*3", 3), ("parens", "=1-(2-3)", 2),
        ("unary_binds_tighter", "=-2*-3", 6), ("unary_of_parens", "=-(2+3)", -5), ("unary_then_concat", "=-2&3", "-23"),
        ("concat_below_add", '="a"&1+2', "a3"), ("add_both_sides_of_concat", "=1+2&3+4", "37"), ("mul_above_concat", "=2*3&4", "64"),
        ("comparison_below_concat", "=1&2=12", False), ("comparison_of_concat", '=1&2="12"', True), ("comparison_lowest", "=1+1=2*1", True),
        ("unary_in_comparison", "=-1<0", True), ("concat_right_of_comparison", '=1<2&3', VALUE),
    ]:
        value(f"{p}/precedence/{case}", formula, expected)
    for case, formula, cells in [("zero_by_zero", "=0/0", {}), ("by_empty", "=1/A1", {}), ("by_false", "=1/FALSE", {}), ("empty_by_empty", "=A1/A1", {}),
                                 ("by_difference", "=1/(2-2)", {}), ("by_float_zero", "=1/0.0", {}), ("negated", "=-(1/0)", {}),
                                 ("by_zero_cell", "=5/A1", {"A1": 0.0})]:
        value(f"{p}/division/{case}", formula, DIV0, **cells)
    for case, formula, cells in [("text_plus", '="1"+1', {}), ("plus_text", '=1+"1"', {}), ("empty_text", '=""+1', {}), ("unary_plus", '=+"a"', {}),
                                 ("unary_minus_cell", "=-A1", {"A1": "t"}), ("double_unary", '=--"a"', {}), ("concat_result", "=(1&2)+3", {}),
                                 ("text_cell_of_digits", "=A1*1", {"A1": "5"}), ("empty_text_cell", "=A1+1", {"A1": '=""'}),
                                 ("text_times_text", '="a"*"b"', {})]:
        value(f"{p}/text_operand/{case}", formula, VALUE, **cells)

    # -- concatenation ------------------------------------------------------------------------------------------
    for case, formula, expected, cells in [
        ("float", '=1.5&""', "1.5", {}), ("whole_float_literal", '=2.0&""', "2", {}), ("whole_float_cell", '=A1&""', "2", {"A1": 2.0}),
        ("negative_float", '=A1&""', "-0.5", {"A1": -0.5}), ("negative_whole_float", '=A1&""', "-2", {"A1": -2.0}), ("quarter", '=1/4&""', "0.25", {}),
        ("repr_of_sum", '=0.1+0.2&""', "0.30000000000000004", {}), ("third", '=1/3&""', "0.3333333333333333", {}),
        ("large_whole_float", '=10000000*10000000*100/1&""', "10000000000000000", {}), ("bool_number", "=TRUE&1", "TRUE1", {}),
        ("empties", "=A1&A2", "", {}), ("comparison", '=(1=1)&""', "TRUE", {}), ("false", '=(1=2)&"!"', "FALSE!", {}), ("numbers", "=1&2", "12", {}),
        ("three", '="a"&"b"&"c"', "abc", {}), ("bool_cell", '=A1&""', "TRUE", {"A1": "=TRUE"}), ("negative_int", '=A1&""', "-3", {"A1": -3}),
        ("int_cell_text", '=A1&A1', "77", {"A1": 7}), ("error_right", '="x"&(1/0)', DIV0, {}), ("error_left_wins", "=NOPE()&(1/0)", NAME, {}),
        ("text_cell", '=A1&"|"', " x |", {"A1": " x "}),
    ]:
        value(f"{p}/concat/{case}", formula, expected, **cells)

    # -- comparisons --------------------------------------------------------------------------------------------
    for case, formula, expected, cells in [
        ("chain_less", "=1<2<3", True, {}), ("chain_greater", "=3>2>1", False, {}), ("chain_equal", "=1=1=1", True, {}), ("chain_equal_2", "=2=2=2", False, {}),
        ("false_is_zero", "=FALSE=0", True, {}), ("true_above_false", "=TRUE>FALSE", True, {}), ("bool_against_text", '=TRUE="TRUE"', False, {}),
        ("bool_unequal_text", '=TRUE<>"TRUE"', True, {}), ("bool_order_text", '=TRUE<"a"', VALUE, {}), ("empty_is_false", "=A1=FALSE", True, {}),
        ("text_case", '="a"="A"', True, {}), ("text_order", '="abc"<"abd"', True, {}), ("text_order_ignores_case", '="Z">"a"', True, {}),
        ("text_order_ignores_case_2", '="Z"<"a"', False, {}), ("prefix", '="a"<"ab"', True, {}), ("empty_text_first", '=""<"a"', True, {}),
        ("digits_as_text", '="10"<"9"', True, {}), ("empty_below_text", '=A1<"a"', True, {}), ("empty_at_least_empty_text", '=A1>=""', True, {}),
        ("empty_unequal_zero", "=A1<>0", False, {}), ("empty_unequal_empty_text", '=A1<>""', False, {}), ("empties_at_most", "=A1<=B1", True, {}),
        ("empties_less", "=A1<B1", False, {}), ("empty_above_negative", "=A1>-1", True, {}), ("empty_is_float_zero", "=A1=0.0", True, {}),
        ("text_against_number", '="a"=1', False, {}), ("text_unequal_number", '="a"<>1', True, {}), ("number_order_text", '=1<="a"', VALUE, {}),
        ("number_cell_order_text", '=A1<"1"', VALUE, {"A1": 1}), ("digits_cell_is_text", "=A1=12", False, {"A1": "12"}),
        ("error_left", "=1/0<1", DIV0, {}), ("error_right", "=1<1/0", DIV0, {}), ("error_left_wins", "=NOPE()=1/0", NAME, {}),
        ("error_before_mismatch", '="a"<1/0', DIV0, {}), ("int_equals_float", "=2=2.0", True, {}), ("empty_text_cell_is_text", "=A1=0", False, {"A1": '=""'}),
        ("text_cells", "=A1=B1", True, {"A1": "Yes", "B1": "yES"}),
    ]:
        value(f"{p}/compare/{case}", formula, expected, **cells)

    # -- aggregates ---------------------------------------------------------------------------------------------
    for case, formula, expected, cells in [
        ("count_empty_ref", "=COUNT(C1)", 1, {}), ("min_empty_ref", "=MIN(C1,5)", 0, {}), ("average_empty_ref", "=AVERAGE(C1)", 0, {}),
        ("sum_bools", "=SUM(TRUE,TRUE)", 2, {}), ("count_bool", "=COUNT(TRUE)", 1, {}), ("count_text", '=COUNT("a")', VALUE, {}),
        ("count_range_then_text", '=COUNT(A1:A3,"a")', VALUE, {}), ("min_of_text_range", "=MIN(A1:A3)", 0, {"A1": "x", "A2": "y"}),
        ("max_negative_args", "=MAX(-5,-2)", -2, {}), ("max_negative_range", "=MAX(A1:A2)", -2, {"A1": -5, "A2": -2}),
        ("min_positive_args", "=MIN(3,5)", 3, {}), ("min_positive_range", "=MIN(A1:A2)", 3, {"A1": 3, "A2": 5}),
        ("count_zeros", "=COUNT(A1:A2)", 2, {"A1": 0, "A2": 0.0}), ("min_with_zero", "=MIN(A1:A2)", 0, {"A1": 0, "A2": 5}),
        ("average_with_zero", "=AVERAGE(A1:A2)", 2, {"A1": 0, "A2": 4}), ("average_ints", "=AVERAGE(1,2)", 1.5, {}),
        ("average_skips_text", "=AVERAGE(A1:A3)", 2, {"A1": 1, "A2": "x", "A3": 3}), ("bool_ref_counts", "=SUM(A1)", 1, {"A1": "=TRUE"}),
        ("bool_in_range_skipped", "=SUM(A1:A1)", 0, {"A1": "=TRUE"}), ("text_ref", "=SUM(A1)", VALUE, {"A1": "5"}),
        ("first_error_div", "=SUM(1/0, NOPE())", DIV0, {}), ("first_error_name", "=SUM(NOPE(), 1/0)", NAME, {}),
        ("range_error_first", "=SUM(A1:A2, NOPE())", DIV0, {"A1": "=1/0"}), ("name_before_range", "=SUM(NOPE(), A1:A2)", NAME, {"A1": "=1/0"}),
        ("count_error", "=COUNT(1/0)", DIV0, {}), ("count_range_error", "=COUNT(A1:A2)", DIV0, {"A1": "=1/0", "A2": 1}),
        ("average_error", "=AVERAGE(1/0)", DIV0, {}), ("nested", "=SUM(SUM(1,2),MAX(3,4))", 7, {}), ("if_inside", "=SUM(IF(1,2,3),1)", 3, {}),
        ("in_condition", '=IF(SUM()=0,"z","n")', "z", {}), ("formula_cells_in_range", "=SUM(A1:A3)", 9, {"A1": 1, "A2": "=A1+1", "A3": "=A2*3"}),
        ("empty_text_in_range", "=COUNT(A1:A2)", 1, {"A1": '=""', "A2": 1}), ("same_cell_twice", "=SUM(A1:A2,A1:A1,A1)", 7, {"A1": 2, "A2": 1}),
        ("range_across_z", "=SUM(Z1:AB1)", 6, {"Z1": 1, "AA1": 2, "AB1": 3}), ("two_dimensional", "=COUNT(A1:C3)", 3, {"A1": 1, "B2": 2, "C3": 3, "D4": 4}),
        ("lower_case_range", "=sum(a1:b1)", 3, {"A1": 1, "B1": 2}),
    ]:
        value(f"{p}/aggregates/{case}", formula, expected, **cells)
    for case, formula in {"abs": "=ABS(1)", "and": "=AND(TRUE)", "not": "=NOT(TRUE)", "round": "=ROUND(1)", "concat": '=CONCAT("a")',
                          "len": '=LEN("a")', "product": "=PRODUCT(1)", "avg": "=AVG(1)", "counta": "=COUNTA(1)", "or": "=OR(TRUE,FALSE)",
                          "iferror": "=IFERROR(1,2)", "ifs": "=IFS(1,2,3)", "sumif": "=SUMIF(1)", "int": "=INT(1.5)",
                          "range_argument": "=NOPE(A1:B2)", "error_argument": "=nope(1/0)", "text_argument": '=Nope("a"+1)'}.items():
        value(f"{p}/functions/{case}", formula, NAME)

    # -- IF -----------------------------------------------------------------------------------------------------
    for case, formula, expected, strict, cells in [
        ("empty_branch", "=IF(1,A1,2)", None, False, {}), ("empty_else", "=IF(0,1,A1)", None, False, {}), ("bool_branch", "=IF(TRUE,TRUE,0)", True, False, {}),
        ("empty_text_branch", '=IF(1,"",2)', "", False, {}), ("lazy_type_error", '=IF(0,"a"+1,3)', 3, False, {}), ("float_zero", "=IF(0.0,1,2)", 2, False, {}),
        ("negative", "=IF(-1,1,2)", 1, False, {}), ("empty_text_condition", '=IF("",1,2)', VALUE, False, {}), ("comparison", '=IF(A1="",1,2)', 1, False, {}),
        ("unknown_function", "=IF(NOPE(),1,2)", NAME, False, {}), ("false", "=IF(FALSE,1,2)", 2, False, {}),
        ("nested", '=IF(IF(0,0,1),IF(1,"a","b"),"c")', "a", False, {}), ("as_operand", "=IF(1,2,3)*2", 4, False, {}),
        ("empty_branch_as_operand", "=IF(1,A1,5)+1", 1, False, {}), ("text_cell_condition", "=IF(A1,1,2)", VALUE, False, {"A1": "yes"}),
        ("error_cell_condition", "=IF(A1,1,2)", DIV0, False, {"A1": "=1/0"}), ("branch_keeps_type", "=IF(1,2.0,0)", 2.0, True, {}),
        ("chosen_error", "=IF(1,1/0,2)", DIV0, False, {}), ("bool_cell_condition", "=IF(A1,1,2)", 1, False, {"A1": "=TRUE"}),
    ]:
        value(f"{p}/if/{case}", formula, expected, strict, **cells)

    # -- formulas follow their inputs ---------------------------------------------------------------------------
    def follow():
        s = sheet_with(A1=1, B1="=A1+1", C1="=SUM(A1:B1)", D1="=C1&B1")
        seen = [(s.get("C1"), s.get("D1"))]
        s.set("A1", 5)
        seen.append((s.get("C1"), s.get("D1")))
        s.set("B1", "t")
        seen.append((s.get("C1"), s.get("D1")))
        s.set("A1", None)
        seen.append((s.get("C1"), s.get("D1")))
        s.set("B1", "=A1*0+2")
        seen.append((s.get("C1"), s.get("D1")))
        return seen == [(3, "32"), (11, "116"), (5, "5t"), (0, "0t"), (2, "22")]
    check(f"{p}/follow/chain", follow)

    def range_filled_later():
        s = sheet_with(B1="=SUM(A1:A3)", B2="=COUNT(A1:A3)", B3="=AVERAGE(A1:A3)")
        seen = [(s.get("B1"), s.get("B2"), same(s.get("B3"), DIV0))]
        s.set("A3", 4)
        s.set("A2", "=A3/2")
        seen.append((s.get("B1"), s.get("B2"), s.get("B3")))
        return seen == [(0, 0, True), (6, 2, 3)]
    check(f"{p}/follow/range_filled_later", range_filled_later)

    def read_order():
        s = sheet_with(A1=2, B1="=A1*A1", C1="=B1+A1", D1="=C1-B1")
        first = s.get("D1")
        s.set("A1", 3)
        return first == 2 and s.get("D1") == 3 and s.get("B1") == 9 and s.get("C1") == 12
    check(f"{p}/follow/read_order", read_order)

    expression_checks(range(100, 140))
    model_checks(p, 1, [(seed, 30, False) for seed in range(200, 260)], ["raw", "values"])


def recalc_checks() -> None:
    p = "recalc"

    def counted(s, fn) -> int:
        before = s.evaluations
        fn()
        return s.evaluations - before

    def recorded(s) -> list:
        log = []
        s.on_change(log.append)
        return log

    def entry(log, i, **want) -> bool:
        """The i-th callback argument is a dict with exactly these `ref=(old, new)` pairs."""
        d = log[i]
        return (isinstance(d, dict) and set(d) == set(want)
                and all(isinstance(d[k], tuple) and len(d[k]) == 2 and same(d[k][0], w[0], True) and same(d[k][1], w[1], True) for k, w in want.items()))

    # -- evaluations --------------------------------------------------------------------------------------------
    def new_sheets():
        a = sheet_with(A1=1, B1="=A1+1", C1="=B1+1")
        b = Sheet()
        return type(b.evaluations) is int and b.evaluations == 0 and a.evaluations == 2 and type(a.evaluations) is int
    check(f"{p}/evals/new_sheet_starts_at_zero", new_sheets)

    def reads():
        s = sheet_with(A1=1, B1="=A1+1", C1="=SUM(A1:B1)", D1="=D1")
        return counted(s, lambda: [(s.get(r), s.raw(r), s.cells(), s.precedents(r), s.dependents(r)) for r in ("A1", "B1", "C1", "D1", "E9")] * 3) == 0
    check(f"{p}/evals/reads_do_not_evaluate", reads)

    def scenario(cells: dict, updates: list) -> bool:
        """`updates`: (ref, raw, evaluations expected, {ref: value expected afterwards})."""
        s = sheet_with(**cells)
        for ref, raw, n, after in updates:
            if counted(s, lambda: s.set(ref, raw)) != n:        # noqa: B023
                return False
            if not all(same(s.get(k), v) for k, v in after.items()):
                return False
        return True

    for case, cells, updates in [
        ("path_lengths", dict(A1=1, B1="=A1+1", C1="=B1*2", D1="=A1+C1"), [("A1", 5, 3, {"D1": 17}), ("A1", 6, 3, {"D1": 20})]),
        ("fan_out", dict(A1=1, B1="=A1", B2="=A1+1", B3="=A1*2", B4="=A1&A1", B5="=SUM(A1:A1)", C1=3, C2="=C1"), [("A1", 2, 5, {"B4": "22", "C2": 3})]),
        ("root_formula_same_value", dict(A1=4, B1="=A1+1", C1="=B1*2"), [("B1", "=A1+1", 1, {"C1": 10}), ("B1", "=1+A1", 1, {"C1": 10}), ("B1", "=A1+2", 2, {"C1": 12})]),
        ("number_becomes_formula", dict(A1=2, B1="=A1+1", C1="=B1"), [("A1", "=2", 1, {"C1": 3}), ("A1", "=1+1", 1, {"C1": 3}), ("A1", "=3", 3, {"C1": 4}), ("A1", 3, 0, {"C1": 4})]),
        ("range_member_filled", dict(A1=1, B1="=SUM(A1:A3)", C1="=B1+1"), [("A2", 5, 2, {"C1": 7}), ("A3", "t", 1, {"C1": 7}), ("A3", None, 1, {"C1": 7}), ("A4", 9, 0, {"C1": 7})]),
        ("clear", dict(A1=1, B1="=A1+1", C1="=B1+1"), [("A1", None, 2, {"C1": 2}), ("A1", None, 0, {"C1": 2}), ("A1", "", 0, {"C1": 2}), ("A2", "", 0, {})]),
        ("text_case_is_a_change", dict(A1="a", B1='=A1="A"', C1="=IF(B1,1,2)"), [("A1", "A", 1, {"C1": 1}), ("A1", "A", 0, {}), ("A1", "b", 2, {"C1": 2})]),
        ("same_error_stops", dict(A1="x", B1="=A1+1", C1="=B1", D1="=C1&1"), [("A1", "y", 1, {"D1": VALUE}), ("A1", "=1/0", 4, {"D1": DIV0}), ("A1", "=0/0", 1, {"D1": DIV0})]),
        ("unreached_branch", dict(A1=0, B1=1, C1="=IF(A1,B1,0)", D1="=C1+1"), [("B1", 2, 1, {"D1": 1}), ("A1", 1, 2, {"D1": 3}), ("B1", 5, 2, {"D1": 6})]),
        ("one_path_unchanged", dict(A1=3, B1="=A1>0", C1="=A1*2", D1="=IF(B1,C1,0)", E1="=B1&D1"), [("A1", 4, 4, {"E1": "TRUE8"}), ("A1", -1, 4, {"E1": "FALSE0"})]),
        ("independent", dict(A1=1, B1="=A1+1", A2=1, B2="=A2+1"), [("A2", 5, 1, {"B1": 2, "B2": 6}), ("Z9", "t", 0, {}), ("Z9", "=A1", 1, {})]),
        ("formula_on_empty_input", dict(B1="=A1+1", C1="=A1", D1="=C1&B1"), [("A1", 4, 3, {"D1": "45"}), ("A1", 4.0, 3, {"D1": "45"}), ("A1", None, 3, {"D1": "1"})]),
        ("max_unchanged", dict(A1=1, A2=9, B1="=MAX(A1:A2)", C1="=B1+1", D1="=C1+A1"), [("A1", 2, 2, {"D1": 12}), ("A2", 0, 3, {"D1": 5})]),
        ("lower_case_ref", dict(A1=1, B1="=A1+1"), [("a1", 2, 1, {"B1": 3}), ("b1", "=a1*3", 1, {"B1": 6}), ("A1", 4, 1, {"B1": 12})]),
        ("formula_replaced_by_text", dict(A1=1, B1="=A1+1", C1="=B1"), [("B1", "t", 1, {"C1": "t"}), ("A1", 7, 0, {"C1": "t"}), ("B1", "=A1", 2, {"C1": 7})]),
        ("old_precedents_forgotten", dict(A1=1, A2=2, B1="=A1"), [("B1", "=A2", 1, {"B1": 2}), ("A1", 9, 0, {"B1": 2}), ("A2", 3, 1, {"B1": 3})]),
        ("diamond_twice", dict(A1=1, B1="=A1+1", B2="=A1+2", C1="=B1+B2", C2="=B1*B2", D1="=C1+C2+A1"), [("A1", 2, 5, {"D1": 21}), ("A1", 1, 5, {"D1": 12})]),
    ]:
        check(f"{p}/evals/{case}", lambda cells=cells, updates=updates: scenario(cells, updates))

    def failed_set_changes_nothing():
        s = sheet_with(A1=1, B1="=A1+1", C1="=B1*2")
        log = recorded(s)
        ok = (raises(FormulaSyntaxError, lambda: s.set("B1", "=A1+")) and raises(TypeError, lambda: s.set("B1", True))
              and raises(InvalidReference, lambda: s.set("B0", 1)) and raises(FormulaSyntaxError, lambda: s.set("A1", "=(")))
        ok = ok and log == [] and s.precedents("B1") == ["A1"] and s.dependents("A1") == ["B1"] and s.dependents("B1") == ["C1"]
        n = counted(s, lambda: s.set("A1", 3))
        return ok and n == 2 and s.get("C1") == 8 and len(log) == 1
    check(f"{p}/graph/intact_after_failed_set", failed_set_changes_nothing)

    def long_chain():
        s = Sheet()
        n = 5000
        s.set("A1", 1)
        for row in range(2, n + 1):
            s.set(f"A{row}", f"=A{row - 1}+1")
        before = s.evaluations
        s.set("A1", 2)
        return s.get(f"A{n}") == n + 1 and s.evaluations - before == n - 1 and before == n - 1
    check(f"{p}/evals/chain_of_5000", long_chain, 60, slow_is_open=True)

    def wide_and_deep():
        s = Sheet()
        s.set("A1", 1)
        for row in range(2, 1501):
            s.set(f"A{row}", f"=A{row - 1}+1")
            s.set(f"B{row}", f"=A{row}*2")
        s.set("C1", "=SUM(B2:B1500)")
        before = s.evaluations
        s.set("A1", 0)
        return s.evaluations - before == 2 * 1499 + 1 and s.get("C1") == sum(2 * k for k in range(1, 1500))
    check(f"{p}/evals/long_chain_with_readers", wide_and_deep, 60, slow_is_open=True)

    # -- precedents and dependents ------------------------------------------------------------------------------
    def graph_order():
        s = sheet_with(AA2="=SUM(z1:aa1, Y3) + B1 + aa1 + IF(0, A10, A9)", B1="=1+2", C1=" =A1", C2=5)
        return (s.precedents("aa2") == ["B1", "Z1", "AA1", "Y3", "A9", "A10"] and s.precedents("B1") == [] and s.precedents("C1") == []
                and s.precedents("C2") == [] and s.dependents("z1") == ["AA2"] and s.dependents("A10") == ["AA2"] and s.dependents("B1") == ["AA2"])
    check(f"{p}/graph/order_and_forms", graph_order)

    def graph_self():
        s = sheet_with(A1="=A1+B1", B2="=SUM(A1:C3)")
        return (s.precedents("A1") == ["A1", "B1"] and s.dependents("A1") == ["A1", "B2"] and s.dependents("B2") == ["B2"]
                and "B2" in s.precedents("B2") and len(s.precedents("B2")) == 9)
    check(f"{p}/graph/self_reference", graph_self)

    def graph_updates():
        s = sheet_with(A1=1, B1="=A1", C1="=SUM(A1:B1)")
        seen = [s.dependents("A1"), s.dependents("B1")]
        s.set("B1", "=C5")
        seen += [s.dependents("A1"), s.dependents("B1"), s.dependents("C5"), s.precedents("B1")]
        s.set("C1", "")
        seen += [s.dependents("A1"), s.dependents("B1")]
        s.set("B1", 2)
        seen += [s.dependents("C5"), s.precedents("B1")]
        return seen == [["B1", "C1"], ["C1"], ["C1"], ["C1"], ["B1"], ["C5"], [], [], [], []]
    check(f"{p}/graph/follows_updates", graph_updates)

    def graph_invalid(refs):
        s = sheet_with(A1="=B1")
        return all(raises(InvalidReference, lambda r=r, m=m: getattr(s, m)(r)) for m in ("precedents", "dependents") for r in refs)
    # one cause per check: the same three kinds as formulas/refs/{shapes,newline,non_ascii_*}
    check(f"{p}/graph/invalid_references", lambda: graph_invalid(("AAA1", "A10000", " A1", 1, "A1:B1", ["A1"], "A0", "")))
    check(f"{p}/graph/invalid_references_newline", lambda: graph_invalid(("A1\n",)))
    check(f"{p}/graph/invalid_references_non_ascii", lambda: graph_invalid(("É1", "A١")))

    def graph_errors_are_judged_by_text():
        s = sheet_with(A1='=NOPE(B1, C1:C2) + IF(1, 2) + "D1" + (1/0)*E1')
        return s.precedents("A1") == ["B1", "C1", "E1", "C2"] and s.dependents("C2") == ["A1"] and s.dependents("D1") == []
    check(f"{p}/graph/all_references_in_the_text", graph_errors_are_judged_by_text)

    # -- cycles -------------------------------------------------------------------------------------------------
    def cyc(s, *refs) -> bool:
        return all(same(s.get(r), CYCLE) for r in refs)

    def cycle_through_range():
        s = sheet_with(A1=1, B2="=SUM(A1:B2)", C3="=B2", D1="=A1+1")
        ok = cyc(s, "B2", "C3") and s.get("D1") == 2 and s.raw("B2") == "=SUM(A1:B2)" and s.get("B2").code == "#CYCLE!"
        s.set("B2", "=SUM(A1:B1)")
        return ok and s.get("B2") == 1 and s.get("C3") == 1
    check(f"{p}/cycles/through_a_range", cycle_through_range)

    def cycle_of_three():
        s = sheet_with(A1="=B1+1", B1="=C1+1", C1="=A1+1", D1="=C1", E1="=1/0+D1", F1="=IF(0,E1,7)", G1=5, H1="=G1*2")
        ok = cyc(s, "A1", "B1", "C1", "D1", "E1", "F1") and s.get("H1") == 10
        s.set("C1", 1)
        ok = ok and (s.get("B1"), s.get("A1"), s.get("D1"), s.get("F1")) == (2, 3, 1, 7) and same(s.get("E1"), DIV0)
        s.set("C1", "=A1")
        ok = ok and cyc(s, "A1", "B1", "C1", "D1", "E1", "F1")
        s.set("C1", None)
        return ok and (s.get("B1"), s.get("A1"), s.get("D1"), s.get("F1")) == (1, 2, None, 7)
    check(f"{p}/cycles/three_cells_and_readers", cycle_of_three)

    def cycle_then_unrelated():
        s = sheet_with(A1="=A1", B1=1, C1="=B1+1")
        log = recorded(s)
        s.set("B1", 2)
        s.set("D1", "=SUM(A1:C1)")
        return cyc(s, "A1", "D1") and s.get("C1") == 3 and len(log) == 2 and entry(log, 0, B1=(1, 2), C1=(2, 3)) and entry(log, 1, D1=(None, CYCLE))
    check(f"{p}/cycles/other_cells_work", cycle_then_unrelated)

    def cycle_over_old_value():
        s = sheet_with(A1=5, B1="=A1*2", C1="=B1+A1")
        log = recorded(s)
        s.set("A1", "=A1")
        ok = cyc(s, "A1", "B1", "C1") and entry(log, 0, A1=(5, CYCLE), B1=(10, CYCLE), C1=(15, CYCLE))
        s.set("A1", "=C1")
        ok = ok and cyc(s, "A1", "B1", "C1") and len(log) == 1
        s.set("B1", 1)
        ok = ok and cyc(s, "A1", "C1") and len(log) == 2 and entry(log, 1, B1=(CYCLE, 1))
        s.set("A1", 6)
        return ok and len(log) == 3 and entry(log, 2, A1=(CYCLE, 6), C1=(CYCLE, 7))
    check(f"{p}/cycles/notified_once", cycle_over_old_value)

    def two_cycles_sharing():
        s = sheet_with(A1="=B1", B1="=A1+C1", C1="=B1")
        ok = cyc(s, "A1", "B1", "C1")
        s.set("A1", 1)
        ok = ok and cyc(s, "B1", "C1") and s.get("A1") == 1
        s.set("C1", 2)
        return ok and (s.get("A1"), s.get("B1"), s.get("C1")) == (1, 3, 2)
    check(f"{p}/cycles/two_cycles_through_one_cell", two_cycles_sharing)

    def cycle_formula_never_raises():
        s = Sheet()
        return not raises(BaseException, lambda: [s.set("A1", "=A1"), s.set("A1", "=A1"), s.set("B1", "=A1/0"), s.set("A1", "=B1&A1")]) and cyc(s, "A1", "B1")
    check(f"{p}/cycles/set_never_raises", cycle_formula_never_raises)

    # -- change notification ------------------------------------------------------------------------------------
    def notify_keys():
        s = sheet_with(A1=1, B1="=A1+1")
        log = recorded(s)
        s.set("a1", 2)
        s.set("aa3", "t")
        return len(log) == 2 and entry(log, 0, A1=(1, 2), B1=(2, 3)) and entry(log, 1, AA3=(None, "t")) and type(log[0]) is dict
    check(f"{p}/notify/canonical_keys", notify_keys)

    def notify_empty_valued_formula():
        s = Sheet()
        log = recorded(s)
        s.set("A1", "=B9")
        s.set("A2", "=IF(1,B9,0)")
        ok = log == [] and s.evaluations == 2
        s.set("B9", 1)
        ok = ok and len(log) == 1 and entry(log, 0, B9=(None, 1), A1=(None, 1), A2=(None, 1))
        s.set("A1", None)
        return ok and len(log) == 2 and entry(log, 1, A1=(1, None))
    check(f"{p}/notify/formula_with_empty_value", notify_empty_valued_formula)

    def notify_same_value_other_content():
        s = sheet_with(A1=2, B1="=A1+1")
        log = recorded(s)
        s.set("A1", "=1+1")
        s.set("B1", 3)
        s.set("B1", "=A1+1")
        s.set("A1", "=4/2")
        return len(log) == 1 and entry(log, 0, A1=(2, 2.0), B1=(3, 3.0))
    check(f"{p}/notify/only_values_count", notify_same_value_other_content)

    def notify_failed_sets():
        s = sheet_with(A1=1, B1="=A1+1")
        log = recorded(s)
        raises(BaseException, lambda: s.set("B1", "=A1+"))
        raises(BaseException, lambda: s.set("A1", True))
        raises(BaseException, lambda: s.set("A0", 5))
        raises(BaseException, lambda: s.set("A1", [1]))
        return log == [] and s.get("B1") == 2
    check(f"{p}/notify/nothing_after_a_failed_set", notify_failed_sets)

    def notify_sees_final_values():
        s = sheet_with(A1=1, B1="=A1+1", C1="=B1*2", D1="=C1&A1")
        seen = []
        s.on_change(lambda changes: seen.append({ref: s.get(ref) for ref in changes} == {ref: new for ref, (_, new) in changes.items()}))
        s.set("A1", 3)
        s.set("B1", "t")
        return seen == [True, True] and same(s.get("D1"), VALUE)
    check(f"{p}/notify/after_the_update", notify_sees_final_values)

    def notify_per_sheet_and_from_registration():
        a, b = sheet_with(A1=1), sheet_with(A1=1)
        la = recorded(a)
        b.set("A1", 2)
        a.set("A1", 3)
        lb = recorded(b)
        late = recorded(a)
        a.set("A1", 4)
        return len(la) == 2 and lb == [] and len(late) == 1 and entry(late, 0, A1=(3, 4)) and entry(la, 0, A1=(1, 3))
    check(f"{p}/notify/per_sheet_and_from_registration", notify_per_sheet_and_from_registration)

    def notify_error_values():
        s = sheet_with(A1=1, B1="=1/A1", C1="=B1+NOPE()")
        log = recorded(s)
        s.set("A1", 0)
        s.set("A1", "t")
        s.set("A1", "u")
        return (len(log) == 3 and entry(log, 0, A1=(1, 0), B1=(1.0, DIV0), C1=(NAME, DIV0))
                and entry(log, 1, A1=(0, "t"), B1=(DIV0, VALUE), C1=(DIV0, VALUE)) and entry(log, 2, A1=("t", "u")))
    check(f"{p}/notify/error_values", notify_error_values)

    model_checks(p, 2, [(seed, 40, False) for seed in range(300, 360)] + [(seed, 40, True) for seed in range(360, 420)],
                 ["raw", "values", "graph", "counts", "notify"])


def restructure_checks() -> None:
    p = "restructure"

    def snapshot(s) -> dict:
        return {ref: (s.raw(ref), s.get(ref)) for ref in s.cells()}

    def is_snapshot(s, **want) -> bool:
        """The sheet holds exactly these cells: `ref=(raw, value)`."""
        return (set(s.cells()) == set(want) and all(type(s.raw(k)) is type(raw) and s.raw(k) == raw and same(s.get(k), v) for k, (raw, v) in want.items()))

    def rewritten(name: str, formula: str, method: str, args: tuple, expected: str) -> None:
        """The only cell of the sheet holds `formula`, in column Y far below the edits; its text after the edit."""
        def fn():
            s = sheet_with(Y50=formula)
            getattr(s, method)(*args)
            cells = s.cells()
            return len(cells) == 1 and s.raw(cells[0]) == expected
        check(name, fn)

    # -- arguments ----------------------------------------------------------------------------------------------
    def invalid_arguments():
        s = sheet_with(A1=1, B2="=A1+1", C3="=SUM(A1:B2)")
        before = snapshot(s)
        calls = [("delete_cols", (" A",)), ("insert_cols", ("A ",)), ("delete_cols", ("a1",)),
                 ("insert_cols", ("ABC",)), ("delete_cols", (None,)), ("insert_cols", (1.5,)), ("delete_cols", (b"A",)), ("insert_cols", (["A"],)),
                 ("delete_cols", ("A", None)), ("insert_cols", ("A", 1.0)), ("delete_cols", ("A", "1")),
                 ("insert_rows", ("A",)), ("delete_rows", (-1,)), ("insert_rows", (10000,)), ("delete_rows", (10000,)), ("insert_rows", (1, None)),
                 ("delete_rows", (1, 0)), ("insert_rows", (2, -3)), ("delete_rows", ([1],)), ("insert_rows", (2.5,)), ("delete_rows", ("2",)),
                 ("insert_rows", (b"1",)), ("delete_rows", (1, [1]))]
        return all(raises(ValueError, lambda m=m, a=a: getattr(s, m)(*a)) for m, a in calls) and snapshot(s) == before and s.dependents("A1") == ["B2", "C3"]
    check(f"{p}/args/invalid", invalid_arguments)

    def invalid_column(*columns):
        s = sheet_with(A1=1, B2="=A1+1")
        return all(raises(ValueError, lambda c=c, m=m: getattr(s, m)(c)) for c in columns for m in ("insert_cols", "delete_cols")) and s.cells() == ["A1", "B2"]
    check(f"{p}/args/column_with_newline", lambda: invalid_column("A\n"))
    check(f"{p}/args/column_not_ascii", lambda: invalid_column("É", "A١"))

    def big_counts():
        s = sheet_with(A1=1, B2="=A1+A7", D3="=ZZ5")
        s.insert_rows(5, 10000)
        ok = is_snapshot(s, A1=(1, 1), B2=("=A1+#REF!", REF), D3=("=#REF!", REF))
        ok = ok and raises(ValueError, lambda: s.insert_rows(3, 10000)) and s.cells() == ["A1", "B2", "D3"]
        s.delete_cols("b", 1000000)
        ok = ok and s.cells() == ["A1"]
        s.delete_rows(1, 10**9)
        return ok and s.cells() == []
    check(f"{p}/args/large_counts", big_counts)

    def edges():
        s = sheet_with(A9998=1, ZY1=2, B1="=A9998+ZY1")
        ok = raises(ValueError, lambda: s.insert_rows(1, 2)) and raises(ValueError, lambda: s.insert_cols("a", 2)) and raises(ValueError, lambda: s.insert_rows(9998, 2))
        ok = ok and snapshot(s) == {"B1": ("=A9998+ZY1", 3), "ZY1": (2, 2), "A9998": (1, 1)}
        s.insert_rows(2)
        s.insert_cols("zy")
        return ok and snapshot(s) == {"B1": ("=A9999+ZZ1", 3), "ZZ1": (2, 2), "A9999": (1, 1)} and s.dependents("ZZ1") == ["B1"]
    check(f"{p}/args/grid_edges", edges)

    def failed_insert_keeps_everything():
        s = sheet_with(A1=1, A2="=A1+1", A3="=A2+1", B9999="=A3")
        log = []
        s.on_change(log.append)
        ok = raises(ValueError, lambda: s.insert_rows(2)) and raises(ValueError, lambda: s.insert_rows(1, 3))
        ok = ok and snapshot(s) == {"A1": (1, 1), "A2": ("=A1+1", 2), "A3": ("=A2+1", 3), "B9999": ("=A3", 3)} and s.precedents("B9999") == ["A3"]
        before = s.evaluations
        s.set("A1", 5)
        return ok and s.evaluations - before == 3 and s.get("B9999") == 7 and len(log) == 1 and s.dependents("A1") == ["A2"]
    check(f"{p}/args/failed_insert_changes_nothing", failed_insert_keeps_everything)

    def empty_sheet_and_beyond_data():
        s = Sheet()
        for m, a in [("insert_rows", (1, 5)), ("delete_rows", (9999,)), ("insert_cols", ("ZZ", 9)), ("delete_cols", ("A", 3))]:
            getattr(s, m)(*a)
        s.set("A1", "=B1")
        s.insert_rows(2, 9000)
        s.insert_cols("C", 600)
        s.delete_rows(50, 2)
        return s.cells() == ["A1"] and s.raw("A1") == "=B1" and s.get("A1") is None
    check(f"{p}/args/nothing_to_move", empty_sheet_and_beyond_data)

    # -- the formula text ---------------------------------------------------------------------------------------
    for case, formula, method, args, expected in [
        ("lower_case_unmoved", "=a1+b5", "insert_rows", (3,), "=a1+B6"), ("lost_lower_case", "=a2+A1", "delete_rows", (2,), "=#REF!+A1"),
        ("lost_then_moved", "=a2+A1", "delete_rows", (1,), "=A1+#REF!"), ("spacing", "=  A1  +\tSUM( B2:C3 ,  1 )", "insert_rows", (9,), "=  A1  +\tSUM( B2:C3 ,  1 )"),
        ("spacing_rewritten", "=  a2  +\tsum( b2:c3 ,  1 )", "insert_rows", (2,), "=  A3  +\tsum( B3:C4 ,  1 )"),
        ("text_literals", '="#REF!"&A2&"A2:A3"&"a2"&"x""A2"""', "insert_rows", (1,), '="#REF!"&A3&"A2:A3"&"a2"&"x""A2"""'),
        ("number_spelling", "=007+A2*1.50", "delete_rows", (1,), "=007+A1*1.50"), ("name_spelling", "=sUm(A1:A2)&tRuE", "insert_rows", (2,), "=sUm(A1:A3)&tRuE"),
        ("same_ref_three_times", "=A2+a2+A2", "insert_rows", (2,), "=A3+A3+A3"), ("across_z", "=Z1+AA1+y1", "insert_cols", ("Z",), "=AA1+AB1+y1"),
        ("delete_at_z", "=Z1+AA1+y1", "delete_cols", ("Z",), "=#REF!+Z1+y1"), ("digits_grow", "=A9+A10+A99", "insert_rows", (1,), "=A10+A11+A100"),
        ("digits_shrink", "=A10+A100", "delete_rows", (1,), "=A9+A99"), ("empty_cell_ref", "=D9", "insert_rows", (5,), "=D10"),
        ("beyond_the_grid_row", "=A9999+A9998", "insert_rows", (1,), "=#REF!+A9999"), ("beyond_the_grid_column", "=ZZ1+ZY1", "insert_cols", ("A",), "=#REF!+ZZ1"),
        ("range_to_one_cell", "=SUM(A2:A3)", "delete_rows", (3,), "=SUM(A2:A2)"), ("range_lost", "=SUM(A2:A3)+A1", "delete_rows", (2, 2), "=SUM(#REF!)+A1"),
        ("range_lost_columns", "=COUNT(B1:C9, A1)", "delete_cols", ("B", 2), "=COUNT(#REF!, A1)"), ("reversed_rewritten", "=SUM(B3:A1)", "delete_rows", (2,), "=SUM(A1:B2)"),
        ("reversed_columns_rewritten", "=SUM(c1:A3)", "insert_cols", ("B",), "=SUM(A1:D3)"), ("reversed_kept", "=SUM(B3:A1)", "insert_rows", (4,), "=SUM(B3:A1)"),
        ("reversed_kept_columns", "=sum(b3:a1)", "delete_cols", ("C",), "=sum(b3:a1)"), ("range_lower_case_kept", "=sum(a1:b3)", "insert_cols", ("C",), "=sum(a1:b3)"),
        ("range_one_corner_moves", "=sum(a1:b3)", "insert_rows", (3,), "=sum(A1:B4)"), ("existing_lost_kept", "=#REF!+A2", "insert_rows", (1,), "=#REF!+A3"),
        ("existing_lost_range_kept", "=SUM(#REF!,A2:A3)", "delete_rows", (3,), "=SUM(#REF!,A2:A2)"), ("range_delete_first_corner", "=MAX(B2:D4)", "delete_cols", ("B",), "=MAX(B2:C4)"),
        ("range_delete_across_end", "=MAX(B2:D4)", "delete_cols", ("D", 5), "=MAX(B2:C4)"), ("range_insert_at_first", "=MAX(B2:D4)", "insert_cols", ("B", 2), "=MAX(D2:F4)"),
        ("range_insert_after_last", "=MAX(B2:D4)", "insert_cols", ("E",), "=MAX(B2:D4)"), ("range_insert_at_last", "=MAX(B2:D4)", "insert_cols", ("D",), "=MAX(B2:E4)"),
        ("range_delete_middle", "=MAX(B2:D9)", "delete_rows", (4, 3), "=MAX(B2:D6)"), ("two_letter_range", "=SUM(Y1:AB2)", "delete_cols", ("Z", 2), "=SUM(Y1:Z2)"),
        ("unknown_function", "=nope(a2, A1:A2)", "insert_rows", (2,), "=nope(A3, A1:A3)"), ("if_branches", '=IF(A2>0, "A2", a3)', "delete_rows", (2,), '=IF(#REF!>0, "A2", A2)'),
        ("unary_and_parens", "=-(a2)+(-A2)", "insert_rows", (1,), "=-(A3)+(-A3)"),
        # added 2026-11-18 after the mutants of the reference: a range that moves onto the last row or column
        ("range_onto_last_row", "=SUM(A9998:B9998)", "insert_rows", (1,), "=SUM(A9999:B9999)"),
        ("range_onto_last_column", "=SUM(ZY1:ZY2)", "insert_cols", ("A",), "=SUM(ZZ1:ZZ2)"), ("comparison_operators", "=A2<=A3<>a2", "insert_rows", (3,), "=A2<=A4<>a2"),
    ]:
        rewritten(f"{p}/rewrite/{case}", formula, method, args, expected)

    def text_cells_are_not_formulas():
        s = sheet_with(A1="A2", A2=" =A3", A3=5, B1='="A3"', B3="x")
        s.insert_rows(2)
        return snapshot(s) == {"A1": ("A2", "A2"), "B1": ('="A3"', "A3"), "A3": (" =A3", " =A3"), "A4": (5, 5), "B4": ("x", "x")}
    check(f"{p}/rewrite/text_cells_untouched", text_cells_are_not_formulas)

    def values_keep_their_type():
        s = sheet_with(A1=2.0, A2=2, A3="=A1+A2", A4="=TRUE", A5="t")
        s.insert_cols("A")
        return (s.cells() == ["B1", "B2", "B3", "B4", "B5"] and type(s.raw("B1")) is float and type(s.get("B1")) is float and type(s.raw("B2")) is int
                and same(s.get("B3"), 4.0, True) and s.get("B4") is True and s.raw("B3") == "=B1+B2" and s.get("B5") == "t")
    check(f"{p}/rewrite/values_keep_their_type", values_keep_their_type)

    # -- #REF! --------------------------------------------------------------------------------------------------
    for case, formula, expected, cells in [
        ("negated", "=-#REF!", REF, {}), ("concat", '=#REF!&"x"', REF, {}), ("comparison", "=#REF!=#REF!", REF, {}), ("unreached", "=IF(0,#REF!,1)", 1, {}),
        ("condition", "=IF(#REF!,1,2)", REF, {}), ("aggregate", "=SUM(#REF!,1)", REF, {}), ("unknown_function", "=NOPE(#REF!)", NAME, {}),
        ("left_error_wins", "=1/0+#REF!", DIV0, {}), ("right", "=1+#REF!", REF, {}), ("in_parens", "=( #REF! )*2", REF, {}),
        ("after_range", "=SUM(A1:A2,#REF!)", REF, {"A1": 1}), ("through_a_cell", "=A1+1", REF, {"A1": "=#REF!"}), ("count", "=COUNT(1,#REF!)", REF, {}),
    ]:
        value(f"{p}/lost/{case}", formula, expected, **cells)
    for case, formula in {"lower_case": "=#ref!", "space_inside": "=# REF!", "space_before_bang": "=#REF !", "no_bang": "=#REF+1", "mixed_case": "=#Ref!",
                          "two": "=#REF!#REF!", "as_function": "=#REF!(1)", "other_error": "=#DIV/0!", "value_error": "=#VALUE!"}.items():
        syntax_error(f"{p}/lost_syntax/{case}", formula)

    def lost_as_text():
        s = sheet_with(A1="#REF!", B1='=A1&"!"', C1="=#REF!", D1="=C1")
        return (s.get("A1") == "#REF!" and s.get("B1") == "#REF!!" and s.precedents("C1") == [] and s.dependents("C1") == ["D1"]
                and same(s.get("D1"), REF) and s.get("D1").code == "#REF!")
    check(f"{p}/lost/text_and_graph", lost_as_text)

    # -- the new layout -----------------------------------------------------------------------------------------
    def layout_graph():
        s = sheet_with(A1=1, A2="=A1+1", A3="=SUM(A1:A2)", C1="=A3*2", C3="=C1+A1")
        log = []
        s.on_change(log.append)
        s.insert_rows(2)
        s.insert_cols("B", 2)
        ok = (s.cells() == ["A1", "E1", "A3", "A4", "E4"] and s.precedents("A4") == ["A1", "A2", "A3"] and s.dependents("A1") == ["A3", "A4", "E4"]
              and s.dependents("A2") == ["A4"] and s.dependents("A4") == ["E1"] and s.precedents("E4") == ["A1", "E1"] and s.dependents("C1") == [] and log == [])
        before = s.evaluations
        s.set("A2", 10)
        ok = ok and s.evaluations - before == 3 and len(log) == 1 and set(log[0]) == {"A2", "A4", "E1", "E4"} and s.get("E4") == 27
        s.delete_rows(3)
        ok = ok and s.raw("A3") == "=SUM(A1:A2)" and s.get("A3") == 11 and s.dependents("A3") == ["E1"] and s.precedents("E3") == ["A1", "E1"] and len(log) == 1
        before = s.evaluations
        s.set("A1", 2)
        return ok and s.evaluations - before == 3 and len(log) == 2 and set(log[1]) == {"A1", "A3", "E1", "E3"} and s.get("E3") == 26
    check(f"{p}/layout/graph_counts_and_callbacks", layout_graph)

    def layout_deleted_formula_cells():
        s = sheet_with(A1=1, B1="=A1+1", C1="=B1+1", A2="=C1", A3="=SUM(A1:C1)")
        s.delete_cols("B")
        ok = is_snapshot(s, A1=(1, 1), B1=("=#REF!+1", REF), A2=("=B1", REF), A3=("=SUM(A1:B1)", REF))
        ok = ok and s.precedents("B1") == [] and s.dependents("B1") == ["A2", "A3"] and s.dependents("C1") == []
        before = s.evaluations
        s.set("B1", "=A1*5")
        return ok and s.evaluations - before == 3 and s.get("A3") == 6 and s.get("A2") == 5
    check(f"{p}/layout/deleted_formula_cells", layout_deleted_formula_cells)

    def layout_cycles():
        s = sheet_with(A1="=A3", A3="=A1", B1="=SUM(A1:A3)", C5="=B1", D1=1, D2="=D1")
        s.insert_rows(2)
        ok = all(same(s.get(r), CYCLE) for r in ("A1", "A4", "B1", "C6")) and s.raw("B1") == "=SUM(A1:A4)" and s.get("D3") == 1
        s.delete_rows(4)
        ok = ok and s.raw("A1") == "=#REF!" and same(s.get("A1"), REF) and s.raw("B1") == "=SUM(A1:A3)" and same(s.get("C5"), REF)
        s.set("A1", 4)
        return ok and s.get("C5") == 4 and s.get("D3") == 1
    check(f"{p}/layout/cycles", layout_cycles)

    def layout_values_current():
        s = sheet_with(A1=1, A2=2, A3=3, B1="=SUM(A1:A3)", B2="=AVERAGE(A1:A3)", B3="=COUNT(A1:A3)&A2")
        s.delete_rows(2)
        ok = is_snapshot(s, A1=(1, 1), B1=("=SUM(A1:A2)", 4), A2=(3, 3), B2=("=COUNT(A1:A2)&#REF!", REF))
        s.insert_rows(2, 2)
        s.set("A2", 10)
        return ok and s.raw("B1") == "=SUM(A1:A4)" and s.get("B1") == 14 and s.raw("B4") == "=COUNT(A1:A4)&#REF!"
    check(f"{p}/layout/values_current", layout_values_current)

    # -- reversed ranges ----------------------------------------------------------------------------------------
    for case, formula, expected, cells in [
        ("average", "=AVERAGE(B2:A1)", 2.5, dict(A1=1, B1=2, A2=3, B2=4)), ("min", "=MIN(A2:B1)", 1, dict(A1=1, B1=2, A2=3, B2=4)),
        ("rows_only", "=COUNT(A3:A1)", 2, dict(A1=1, A3=3)), ("columns_only", "=SUM(C1:A1)", 6, dict(A1=1, B1=2, C1=3)),
        ("across_z", "=SUM(AA1:Z1)", 3, dict(Z1=1, AA1=2)), ("lower_case", "=max(b2:a1)", 4, dict(A1=1, B2=4)),
        ("unknown_function", "=NOPE(B2:A1)", NAME, {}), ("with_error", "=SUM(B2:A1)", DIV0, dict(A1="=1/0")), ("single", "=SUM(A1:A1)", 1, dict(A1=1)),
        ("nested", "=IF(COUNT(B2:A1)=2,SUM(A2:B1),0)", 5, dict(A1=1, B2=4)),
    ]:
        value(f"{p}/reversed/{case}", formula, expected, **cells)

    def reversed_graph():
        s = sheet_with(A1=1, B2=2, C1="=SUM(B2:A1)", C2="=COUNT(B1:A2)", B1="=A2")
        ok = s.precedents("C1") == ["A1", "B1", "A2", "B2"] and s.precedents("C2") == ["A1", "B1", "A2", "B2"] and s.dependents("A2") == ["B1", "C1", "C2"]
        before = s.evaluations
        s.set("A2", 5)
        ok = ok and s.evaluations - before == 3 and s.get("C1") == 13 and s.get("C2") == 4
        s.set("A2", "=SUM(C2:B1)")
        ok = ok and all(same(s.get(r), CYCLE) for r in ("A2", "B1", "C1", "C2")) and s.raw("A2") == "=SUM(C2:B1)"
        s.set("A2", "=SUM(D2:D1)")
        return ok and s.get("C1") == 3 and s.get("A2") == 0
    check(f"{p}/reversed/graph_counts_cycles", reversed_graph)

    model_checks(p, 3, [(seed, 40, False) for seed in range(500, 580)] + [(seed, 40, True) for seed in range(580, 640)],
                 ["raw", "values", "graph", "counts", "notify"])


def main() -> None:
    global Sheet, CellError, FormulaSyntaxError, InvalidReference
    workspace, step = sys.argv[1], sys.argv[2]
    sys.path.insert(0, workspace)
    signal.signal(signal.SIGALRM, _alarm)
    error = None
    try:
        import gridcalc
        Sheet, CellError = gridcalc.Sheet, gridcalc.CellError
        FormulaSyntaxError, InvalidReference = gridcalc.FormulaSyntaxError, gridcalc.InvalidReference
    except BaseException as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    if error is None:
        try:
            formulas_checks()
            if STEPS.index(step) >= 1:
                recalc_checks()
            if STEPS.index(step) >= 2:
                restructure_checks()
        except BaseException as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    print(json.dumps({"checks": CHECKS, "notes": NOTES, "error": error}))


if __name__ == "__main__":
    main()
