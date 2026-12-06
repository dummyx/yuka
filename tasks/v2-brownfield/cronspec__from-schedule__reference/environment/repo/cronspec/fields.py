"""Parsing of individual cron fields into sets of allowed integers."""

from __future__ import annotations

MONTH_NAMES = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1
    )
}
WEEKDAY_NAMES = {name: number for number, name in enumerate(("sun", "mon", "tue", "wed", "thu", "fri", "sat"))}

# (field name, lowest value, highest value, symbolic names) in expression order
FIELD_SPECS = (
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day", 1, 31, None),
    ("month", 1, 12, MONTH_NAMES),
    ("weekday", 0, 6, WEEKDAY_NAMES),
)


def parse_field(text: str, lo: int, hi: int, names: dict[str, int] | None = None, field: str = "field") -> frozenset[int]:
    """Return the set of values selected by one cron field. See README.md."""
    raise NotImplementedError
