"""``CronExpr``: a parsed five-field cron expression. Public API of the package."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from .errors import CronParseError
from .fields import FIELD_SPECS, parse_field

MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
_SEPARATOR = re.compile(r"[ \t]+")


@dataclass(frozen=True)
class CronExpr:
    """Minute, hour, day-of-month, month and day-of-week selections of one expression."""

    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]
    day_restricted: bool
    weekday_restricted: bool
    text: str = field(default="", compare=False)

    @classmethod
    def parse(cls, text: str) -> CronExpr:
        if not isinstance(text, str):
            raise TypeError(f"expression must be a str, not {type(text).__name__}")
        stripped = text.strip()
        stripped = MACROS.get(stripped.lower(), stripped)
        parts = _SEPARATOR.split(stripped) if stripped else []
        if len(parts) != 5:
            raise CronParseError(f"expected 5 fields, got {len(parts)} in {text!r}")
        sets = [parse_field(part, lo, hi, names, name) for part, (name, lo, hi, names) in zip(parts, FIELD_SPECS, strict=True)]
        return cls(*sets, day_restricted=parts[2] != "*", weekday_restricted=parts[4] != "*", text=" ".join(parts))

    def __str__(self) -> str:
        return self.text

    def matches(self, dt: datetime) -> bool:
        """True if the wall-clock minute of ``dt`` is selected (seconds and tzinfo are ignored)."""
        if dt.minute not in self.minutes or dt.hour not in self.hours or dt.month not in self.months:
            return False
        day_ok = dt.day in self.days
        weekday_ok = (dt.weekday() + 1) % 7 in self.weekdays
        if self.day_restricted and self.weekday_restricted:
            return day_ok or weekday_ok
        return day_ok and weekday_ok
