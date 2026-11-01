"""``CronExpr``: a parsed five-field cron expression. Public API of the package."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .errors import CronParseError, UnreachableSchedule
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

# Every satisfiable expression matches within this many years (29 February is the slowest
# case: 2096 -> 2104). Searching further only confirms that the schedule is unreachable.
MAX_SEARCH_YEARS = 8
ONE_MINUTE = timedelta(minutes=1)
ONE_DAY = timedelta(days=1)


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

    # -- matching -----------------------------------------------------------------------

    def _day_matches(self, d: date) -> bool:
        if d.month not in self.months:
            return False
        day_ok = d.day in self.days
        weekday_ok = (d.weekday() + 1) % 7 in self.weekdays
        if self.day_restricted and self.weekday_restricted:
            return day_ok or weekday_ok
        return day_ok and weekday_ok

    def matches(self, dt: datetime) -> bool:
        """True if the wall-clock minute of ``dt`` is selected (seconds and tzinfo are ignored)."""
        return dt.minute in self.minutes and dt.hour in self.hours and self._day_matches(dt.date())

    # -- scheduling ---------------------------------------------------------------------

    def _search(self, start: datetime, forward: bool) -> datetime:
        """Earliest (latest) selected whole minute at or after (before) the whole minute ``start``."""
        hours = sorted(self.hours, reverse=not forward)
        minutes = sorted(self.minutes, reverse=not forward)
        day = start.date()
        last_year = start.year + MAX_SEARCH_YEARS + 1 if forward else start.year - MAX_SEARCH_YEARS - 1
        first_day = True
        while (day.year <= last_year) if forward else (day.year >= last_year):
            if self._day_matches(day):
                for hour in hours:
                    if first_day and ((hour < start.hour) if forward else (hour > start.hour)):
                        continue
                    for minute in minutes:
                        if first_day and hour == start.hour and ((minute < start.minute) if forward else (minute > start.minute)):
                            continue
                        return datetime.combine(day, time(hour, minute), tzinfo=start.tzinfo)
            first_day = False
            day = day + ONE_DAY if forward else day - ONE_DAY
        raise UnreachableSchedule(f"{self.text!r} never matches")

    def next(self, after: datetime) -> datetime:
        """The earliest selected whole minute strictly after ``after`` (same tzinfo)."""
        return self._search(after.replace(second=0, microsecond=0) + ONE_MINUTE, forward=True)

    def prev(self, before: datetime) -> datetime:
        """The latest selected whole minute strictly before ``before`` (same tzinfo)."""
        start = before.replace(second=0, microsecond=0)
        if start == before:
            start -= ONE_MINUTE
        return self._search(start, forward=False)

    def occurrences(self, start: datetime, n: int) -> list[datetime]:
        """The first ``n`` selected minutes strictly after ``start``."""
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError("n must be a non-negative int")
        out: list[datetime] = []
        current = start
        for _ in range(n):
            current = self.next(current)
            out.append(current)
        return out

    def between(self, start: datetime, end: datetime) -> list[datetime]:
        """All selected minutes ``t`` with ``start <= t < end``, in order."""
        out: list[datetime] = []
        if start >= end:
            return out
        try:
            current = self.next(start - timedelta(microseconds=1))
            while current < end:
                out.append(current)
                current = self.next(current)
        except UnreachableSchedule:
            pass
        return out
