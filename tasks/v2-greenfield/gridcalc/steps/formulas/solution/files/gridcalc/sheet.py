"""The sheet: cells addressed by references such as ``A1``. Public API of the package."""

from __future__ import annotations

from .evaluate import evaluate
from .formula import Node, parse
from .refs import Coord, format_ref, parse_ref, row_major


class Sheet:
    """A grid of cells holding numbers, text or formulas. See README.md."""

    def __init__(self) -> None:
        self._raw: dict[Coord, object] = {}
        self._formulas: dict[Coord, Node] = {}

    def set(self, ref: str, raw) -> None:
        """Put a number, text or formula (a string starting with ``=``) into a cell; ``None`` clears it."""
        coord = parse_ref(ref)
        if isinstance(raw, bool) or not (raw is None or isinstance(raw, (int, float, str))):
            raise TypeError(f"a cell holds a number, text or a formula, not {type(raw).__name__}")
        formula = parse(raw[1:]) if isinstance(raw, str) and raw.startswith("=") else None
        self._formulas.pop(coord, None)
        if raw is None or raw == "":
            self._raw.pop(coord, None)
            return
        self._raw[coord] = raw
        if formula is not None:
            self._formulas[coord] = formula

    def get(self, ref: str):
        """The cell's value: a number, text, boolean, ``None`` (empty) or a ``CellError``."""
        return self._value(parse_ref(ref))

    def _value(self, coord: Coord):
        formula = self._formulas.get(coord)
        if formula is None:
            return self._raw.get(coord)
        return evaluate(formula, self._value)

    def raw(self, ref: str):
        """What was put into the cell (``None`` for an empty cell)."""
        return self._raw.get(parse_ref(ref))

    def cells(self) -> list[str]:
        """References of all non-empty cells, by row and then by column."""
        return [format_ref(coord) for coord in sorted(self._raw, key=row_major)]
