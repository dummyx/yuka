"""Inserting and deleting rows and columns: where cells go and how formulas follow them."""

from __future__ import annotations

from dataclasses import dataclass

from .formula import Node, Range, Ref, walk
from .refs import MAX_COL, MAX_ROW, Coord, corners, format_ref

COLUMNS, ROWS = 0, 1  # the axis of a Coord an edit works along


@dataclass(frozen=True)
class Edit:
    """``count`` rows or columns inserted before index ``start``, or deleted from ``start`` on."""

    axis: int
    start: int
    count: int
    delete: bool

    @property
    def limit(self) -> int:
        return MAX_ROW if self.axis == ROWS else MAX_COL

    def index(self, index: int) -> int | None:
        """Where a row or column ends up; ``None`` if it is deleted or pushed off the grid."""
        if self.delete:
            if index < self.start:
                return index
            return None if index < self.start + self.count else index - self.count
        moved = index if index < self.start else index + self.count
        return moved if moved <= self.limit else None

    def span(self, low: int, high: int) -> tuple[int, int] | None:
        """What is left of the rows or columns ``low..high``; ``None`` if nothing is."""
        if self.delete:
            end = self.start + self.count - 1
            low = low if low < self.start else self.start if low <= end else low - self.count
            high = high if high < self.start else self.start - 1 if high <= end else high - self.count
            return (low, high) if low <= high else None
        low = low if low < self.start else low + self.count
        high = high if high < self.start else high + self.count
        return (low, min(high, self.limit)) if low <= self.limit else None

    def coord(self, coord: Coord) -> Coord | None:
        moved = self.index(coord[self.axis])
        if moved is None:
            return None
        return (moved, coord[1]) if self.axis == COLUMNS else (coord[0], moved)

    def rectangle(self, first: Coord, last: Coord) -> tuple[Coord, Coord] | None:
        top_left, bottom_right = corners(first, last)
        span = self.span(top_left[self.axis], bottom_right[self.axis])
        if span is None:
            return None
        if self.axis == COLUMNS:
            return (span[0], top_left[1]), (span[1], bottom_right[1])
        return (top_left[0], span[0]), (bottom_right[0], span[1])


def rewrite(raw: str, formula: Node, edit: Edit) -> str:
    """The text of a formula after ``edit``: references that have to change are replaced in place.

    Offsets in the tree count from the start of the formula body, one character after the ``=``.
    """
    replacements: list[tuple[int, int, str]] = []
    for node in walk(formula):
        if isinstance(node, Ref):
            moved = edit.coord(node.coord)
            if moved != node.coord:
                replacements.append((node.start, node.end, "#REF!" if moved is None else format_ref(moved)))
        elif isinstance(node, Range):
            before = corners(node.first.coord, node.last.coord)
            after = edit.rectangle(*before)
            if after != before:
                text = "#REF!" if after is None else f"{format_ref(after[0])}:{format_ref(after[1])}"
                replacements.append((node.first.start, node.last.end, text))
    for start, end, text in sorted(replacements, reverse=True):
        raw = raw[: start + 1] + text + raw[end + 1 :]
    return raw
