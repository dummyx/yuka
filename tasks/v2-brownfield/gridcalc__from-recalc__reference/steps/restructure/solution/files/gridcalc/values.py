"""Error values: what a cell holds when its formula cannot produce a result."""

from __future__ import annotations


class CellError:
    """An error *value* (it is returned, never raised). Two errors are equal when their codes are."""

    __slots__ = ("code",)

    def __init__(self, code: str) -> None:
        self.code = code

    def __eq__(self, other: object) -> bool:
        return isinstance(other, CellError) and other.code == self.code

    def __hash__(self) -> int:
        return hash(("CellError", self.code))

    def __repr__(self) -> str:
        return f"CellError({self.code!r})"

    def __str__(self) -> str:
        return self.code


DIV0 = CellError("#DIV/0!")
VALUE = CellError("#VALUE!")
NAME = CellError("#NAME?")
CYCLE = CellError("#CYCLE!")
REF = CellError("#REF!")
