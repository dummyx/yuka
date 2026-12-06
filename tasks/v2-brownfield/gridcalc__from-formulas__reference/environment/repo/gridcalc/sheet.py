"""The sheet: cells addressed by references such as ``A1``. Public API of the package."""

from __future__ import annotations


class Sheet:
    """A grid of cells holding numbers, text or formulas. See README.md."""

    def set(self, ref: str, raw) -> None:
        """Put a number, text or formula (a string starting with ``=``) into a cell; ``None`` clears it."""
        raise NotImplementedError

    def get(self, ref: str):
        """The cell's value: a number, text, boolean, ``None`` (empty) or a ``CellError``."""
        raise NotImplementedError

    def raw(self, ref: str):
        """What was put into the cell (``None`` for an empty cell)."""
        raise NotImplementedError

    def cells(self) -> list[str]:
        """References of all non-empty cells."""
        raise NotImplementedError
