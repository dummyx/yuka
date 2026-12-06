"""Evaluating a syntax tree against a sheet.

``lookup(coord)`` returns the value of a cell: a number, text, a boolean, ``None`` for an empty
cell, or a ``CellError``. Errors are values here too: they are returned, never raised.
"""

from __future__ import annotations

from typing import Callable

from .formula import COMPARISONS, Binary, Bool, Call, Lost, Node, Num, Range, Ref, Text, Unary
from .refs import Coord, range_coords
from .values import DIV0, NAME, REF, VALUE, CellError

Lookup = Callable[[Coord], object]


def evaluate(node: Node, lookup: Lookup):
    if isinstance(node, (Num, Text, Bool)):
        return node.value
    if isinstance(node, Ref):
        return lookup(node.coord)
    if isinstance(node, Lost):
        return REF
    if isinstance(node, Unary):
        value = _number(evaluate(node.operand, lookup))
        if isinstance(value, CellError):
            return value
        return -value if node.op == "-" else value
    if isinstance(node, Binary):
        return _binary(node.op, evaluate(node.left, lookup), evaluate(node.right, lookup))
    if isinstance(node, Call):
        function = _FUNCTIONS.get(node.name)
        return NAME if function is None else function(node.args, lookup)
    return VALUE  # a range outside a function argument cannot be parsed, so this is not reached


def _number(value):
    """Coerce an operand to a number, or return the error that results."""
    if isinstance(value, CellError):
        return value
    if isinstance(value, bool):
        return int(value)
    if value is None:
        return 0
    if isinstance(value, str):
        return VALUE
    return value


def text_form(value) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if value is None:
        return ""
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value)


def _binary(op: str, left, right):
    if op == "&":
        for value in (left, right):
            if isinstance(value, CellError):
                return value
        return text_form(left) + text_form(right)
    if op in COMPARISONS:
        return _compare(op, left, right)
    a = _number(left)
    if isinstance(a, CellError):
        return a
    b = _number(right)
    if isinstance(b, CellError):
        return b
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    return DIV0 if b == 0 else a / b


def _compare(op: str, left, right):
    for value in (left, right):
        if isinstance(value, CellError):
            return value
    if left is None and right is None:
        left = right = 0
    elif left is None:
        left = "" if isinstance(right, str) else 0
    elif right is None:
        right = "" if isinstance(left, str) else 0
    if isinstance(left, str) != isinstance(right, str):  # a number against text
        if op == "=":
            return False
        return True if op == "<>" else VALUE
    if isinstance(left, str):
        left, right = left.casefold(), right.casefold()
    if op == "=":
        return left == right
    if op == "<>":
        return left != right
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    return left >= right


def _numbers(args: tuple[Node, ...], lookup: Lookup):
    """The numbers an aggregate function sees, or the first error among its arguments."""
    numbers: list[int | float] = []
    for arg in args:
        if isinstance(arg, Range):
            for coord in range_coords(arg.first.coord, arg.last.coord):
                value = lookup(coord)
                if isinstance(value, CellError):
                    return value
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    numbers.append(value)  # text, booleans and empty cells in a range are skipped
        else:
            value = _number(evaluate(arg, lookup))
            if isinstance(value, CellError):
                return value
            numbers.append(value)
    return numbers


def _aggregate(reduce: Callable[[list], object]):
    def function(args: tuple[Node, ...], lookup: Lookup):
        numbers = _numbers(args, lookup)
        return numbers if isinstance(numbers, CellError) else reduce(numbers)

    return function


def _if(args: tuple[Node, ...], lookup: Lookup):
    if len(args) != 3 or any(isinstance(arg, Range) for arg in args):
        return VALUE
    condition = _number(evaluate(args[0], lookup))
    if isinstance(condition, CellError):
        return condition
    return evaluate(args[1] if condition else args[2], lookup)  # the other branch is not evaluated


_FUNCTIONS = {
    "SUM": _aggregate(sum),
    "MIN": _aggregate(lambda numbers: min(numbers) if numbers else 0),
    "MAX": _aggregate(lambda numbers: max(numbers) if numbers else 0),
    "COUNT": _aggregate(len),
    "AVERAGE": _aggregate(lambda numbers: sum(numbers) / len(numbers) if numbers else DIV0),
    "IF": _if,
}
