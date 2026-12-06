"""Cell references: ``A1`` notation and the grid's limits."""

from __future__ import annotations

import re

from .errors import InvalidReference

MAX_COL = 702  # column ZZ
MAX_ROW = 9999

Coord = tuple[int, int]  # (column, row), both 1-based

_REF = re.compile(r"([A-Za-z]{1,2})([1-9][0-9]{0,3})\Z")


def column_index(letters: str) -> int:
    """``A`` -> 1, ``Z`` -> 26, ``AA`` -> 27, ``ZZ`` -> 702."""
    index = 0
    for ch in letters.upper():
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index


def column_letters(index: int) -> str:
    letters = ""
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return letters


def is_ref(text: str) -> bool:
    return _REF.match(text) is not None


def parse_ref(text: object) -> Coord:
    match = _REF.match(text) if isinstance(text, str) else None
    if match is None:
        raise InvalidReference(f"not a cell reference: {text!r}")
    return column_index(match.group(1)), int(match.group(2))


def format_ref(coord: Coord) -> str:
    return f"{column_letters(coord[0])}{coord[1]}"


def row_major(coord: Coord) -> tuple[int, int]:
    """Sort key: by row, then by column (A1, B1, A2, ...)."""
    return coord[1], coord[0]


def range_coords(first: Coord, last: Coord) -> list[Coord]:
    """The cells of the rectangle ``first:last`` in row-major order."""
    return [(col, row) for row in range(first[1], last[1] + 1) for col in range(first[0], last[0] + 1)]
