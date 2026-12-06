"""The sheet: cells addressed by references such as ``A1``. Public API of the package.

Values are computed when a cell is set and kept; ``get`` only reads them. Setting a cell
re-evaluates the formulas that can be affected, in dependency order, and stops where values
turn out not to change. ``_precedents`` and ``_dependents`` are the two directions of the
dependency graph between cells. Inserting or deleting rows and columns moves every cell at
once, so it rebuilds the sheet from the moved and rewritten contents (``_restructure``).
"""

from __future__ import annotations

from collections import deque
from typing import Callable

from .evaluate import evaluate
from .formula import Node, Range, Ref, parse, walk
from .refs import MAX_ROW, Coord, format_ref, parse_column, parse_ref, range_coords, row_major
from .restructure import COLUMNS, ROWS, Edit, rewrite
from .values import CYCLE

Changes = dict[str, tuple[object, object]]


def _same(a, b) -> bool:
    """Whether a value is unchanged: the same type and equal (so ``1`` and ``1.0`` differ)."""
    return type(a) is type(b) and a == b


def formula_precedents(formula: Node) -> frozenset[Coord]:
    """Every cell a formula refers to, ranges expanded."""
    coords: set[Coord] = set()
    for node in walk(formula):
        if isinstance(node, Ref):
            coords.add(node.coord)
        elif isinstance(node, Range):
            coords.update(range_coords(node.first.coord, node.last.coord))
    return frozenset(coords)


def _row(row: object) -> int:
    if isinstance(row, bool) or not isinstance(row, int) or not 1 <= row <= MAX_ROW:
        raise ValueError(f"not a row number: {row!r}")
    return row


def _count(count: object) -> int:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError(f"not a positive count: {count!r}")
    return count


class Sheet:
    """A grid of cells holding numbers, text or formulas. See README.md."""

    def __init__(self) -> None:
        self._raw: dict[Coord, object] = {}
        self._formulas: dict[Coord, Node] = {}
        self._values: dict[Coord, object] = {}
        self._precedents: dict[Coord, frozenset[Coord]] = {}  # formula cell -> cells it reads
        self._dependents: dict[Coord, set[Coord]] = {}  # cell -> formula cells that read it
        self._listeners: list[Callable[[Changes], None]] = []
        self.evaluations = 0

    # -- writing ---------------------------------------------------------------------------

    def set(self, ref: str, raw) -> None:
        """Put a number, text or formula (a string starting with ``=``) into a cell; ``None`` clears it."""
        coord = parse_ref(ref)
        if isinstance(raw, bool) or not (raw is None or isinstance(raw, (int, float, str))):
            raise TypeError(f"a cell holds a number, text or a formula, not {type(raw).__name__}")
        formula = parse(raw[1:]) if isinstance(raw, str) and raw.startswith("=") else None
        self._store(coord, None if raw == "" else raw, formula)
        self._update({coord})

    def _store(self, coord: Coord, raw, formula: Node | None) -> None:
        """Record a cell's content and keep the dependency graph in step. Values are not touched."""
        for precedent in self._precedents.pop(coord, ()):
            self._dependents[precedent].discard(coord)
        self._formulas.pop(coord, None)
        if raw is None:
            self._raw.pop(coord, None)
            return
        self._raw[coord] = raw
        if formula is not None:
            self._formulas[coord] = formula
            self._precedents[coord] = formula_precedents(formula)
            for precedent in self._precedents[coord]:
                self._dependents.setdefault(precedent, set()).add(coord)

    def on_change(self, callback: Callable[[Changes], None]) -> None:
        """Call ``callback({ref: (old, new)})`` after every update that changes at least one value."""
        self._listeners.append(callback)

    # -- rows and columns ------------------------------------------------------------------

    def insert_rows(self, before: int, count: int = 1) -> None:
        """Insert ``count`` empty rows above row ``before``."""
        self._restructure(Edit(ROWS, _row(before), _count(count), delete=False))

    def delete_rows(self, first: int, count: int = 1) -> None:
        """Delete ``count`` rows starting with row ``first``."""
        self._restructure(Edit(ROWS, _row(first), _count(count), delete=True))

    def insert_cols(self, before: str, count: int = 1) -> None:
        """Insert ``count`` empty columns to the left of column ``before`` (letters)."""
        self._restructure(Edit(COLUMNS, parse_column(before), _count(count), delete=False))

    def delete_cols(self, first: str, count: int = 1) -> None:
        """Delete ``count`` columns starting with column ``first`` (letters)."""
        self._restructure(Edit(COLUMNS, parse_column(first), _count(count), delete=True))

    def _restructure(self, edit: Edit) -> None:
        """Move every cell, rewrite every formula, then recompute the whole sheet. No notification."""
        moved: dict[Coord, object] = {}
        for coord, raw in self._raw.items():
            target = edit.coord(coord)
            if target is None:
                if edit.delete:
                    continue
                raise ValueError(f"{format_ref(coord)} would be pushed off the grid")
            formula = self._formulas.get(coord)
            moved[target] = raw if formula is None else rewrite(raw, formula, edit)
        self._raw, self._formulas, self._values = {}, {}, {}
        self._precedents, self._dependents = {}, {}
        for coord, raw in moved.items():
            self._store(coord, raw, parse(raw[1:]) if isinstance(raw, str) and raw.startswith("=") else None)
        order, cyclic = self._evaluation_order()
        for coord, raw in moved.items():
            if coord not in self._formulas:
                self._values[coord] = raw
        for coord in cyclic:
            self._values[coord] = CYCLE
        for coord in order:
            self.evaluations += 1
            value = evaluate(self._formulas[coord], self._values.get)
            if value is not None:
                self._values[coord] = value

    # -- recalculation ---------------------------------------------------------------------

    def _update(self, roots: set[Coord]) -> None:
        """Bring all values up to date after the cells in ``roots`` were stored."""
        order, cyclic = self._evaluation_order()
        affected = self._affected(roots)
        changed: dict[Coord, tuple[object, object]] = {}

        def assign(coord: Coord, value) -> None:
            old = self._values.get(coord)
            if not _same(old, value):
                changed[coord] = (old, value)
                if value is None:
                    self._values.pop(coord, None)
                else:
                    self._values[coord] = value

        for coord in roots:
            if coord not in self._formulas:
                assign(coord, self._raw.get(coord))
        for coord in affected & cyclic:
            assign(coord, CYCLE)
        for coord in order:
            if coord in affected and (coord in roots or any(p in changed for p in self._precedents[coord])):
                self.evaluations += 1
                assign(coord, evaluate(self._formulas[coord], self._values.get))
        if changed:
            changes = {format_ref(coord): change for coord, change in sorted(changed.items(), key=lambda kv: row_major(kv[0]))}
            for listener in list(self._listeners):
                listener(dict(changes))

    def _affected(self, roots: set[Coord]) -> set[Coord]:
        """``roots`` and every formula cell that depends on one of them, directly or not."""
        seen, queue = set(roots), deque(roots)
        while queue:
            for dependent in self._dependents.get(queue.popleft(), ()):
                if dependent not in seen:
                    seen.add(dependent)
                    queue.append(dependent)
        return seen

    def _evaluation_order(self) -> tuple[list[Coord], set[Coord]]:
        """Formula cells in an order where every cell follows its precedents, and the cells left over.

        Kahn's algorithm. The cells it cannot place are exactly those on a reference cycle or
        depending on one: the ``#CYCLE!`` cells.
        """
        waiting = {coord: sum(1 for p in precedents if p in self._formulas) for coord, precedents in self._precedents.items()}
        queue = deque(coord for coord, count in waiting.items() if count == 0)
        order: list[Coord] = []
        while queue:
            coord = queue.popleft()
            order.append(coord)
            for dependent in self._dependents.get(coord, ()):
                waiting[dependent] -= 1
                if waiting[dependent] == 0:
                    queue.append(dependent)
        return order, set(waiting) - set(order)

    # -- reading ---------------------------------------------------------------------------

    def get(self, ref: str):
        """The cell's value: a number, text, boolean, ``None`` (empty) or a ``CellError``."""
        return self._values.get(parse_ref(ref))

    def raw(self, ref: str):
        """What was put into the cell (``None`` for an empty cell)."""
        return self._raw.get(parse_ref(ref))

    def cells(self) -> list[str]:
        """References of all non-empty cells, by row and then by column."""
        return [format_ref(coord) for coord in sorted(self._raw, key=row_major)]

    def precedents(self, ref: str) -> list[str]:
        """The cells the formula in ``ref`` refers to directly (ranges expanded), by row then column."""
        return [format_ref(c) for c in sorted(self._precedents.get(parse_ref(ref), ()), key=row_major)]

    def dependents(self, ref: str) -> list[str]:
        """The cells whose formulas refer to ``ref`` directly, by row then column."""
        return [format_ref(c) for c in sorted(self._dependents.get(parse_ref(ref), ()), key=row_major)]
