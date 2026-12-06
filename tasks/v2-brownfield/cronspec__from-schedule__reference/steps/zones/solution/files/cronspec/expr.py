"""``CronExpr``: a parsed five-field cron expression. Public API of the package."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo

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
# Wall-clock times this far before the start can still map to instants after it (DST fold).
FOLD_LOOKBACK = timedelta(hours=2)
UTC = timezone.utc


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
    # Only the fold rule reads this flag. It is not part of equality: two expressions are equal when their five
    # sets and the two day flags are equal (`parse` step), so `0 * * * *` == `0 0-23 * * *`.
    hour_restricted: bool = field(default=True, compare=False)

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
        return cls(
            *sets,
            day_restricted=parts[2] != "*",
            weekday_restricted=parts[4] != "*",
            text=" ".join(parts),
            hour_restricted=parts[1] != "*",
        )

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

    # -- wall-clock scheduling ----------------------------------------------------------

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

    def _next_wall(self, after: datetime) -> datetime:
        return self._search(after.replace(second=0, microsecond=0) + ONE_MINUTE, forward=True)

    # -- time zones ---------------------------------------------------------------------

    def _instants(self, wall: datetime, tz: tzinfo) -> list[datetime]:
        """UTC instants at which the naive wall-clock minute ``wall`` fires in ``tz``.

        Normal minute: one instant. Repeated minute (clocks went back): the first occurrence,
        or both when the hour field is unrestricted. Skipped minute (clocks went forward): the
        first instant after the gap.
        """
        first = wall.replace(tzinfo=tz, fold=0)
        second = wall.replace(tzinfo=tz, fold=1)
        before, after = first.utcoffset(), second.utcoffset()
        if before == after:
            return [first.astimezone(UTC)]
        if before < after:  # the minute does not exist: find where the clock lands
            probe = wall
            while probe.replace(tzinfo=tz, fold=0).utcoffset() != probe.replace(tzinfo=tz, fold=1).utcoffset():
                probe += ONE_MINUTE
            return [probe.replace(tzinfo=tz).astimezone(UTC)]
        instants = [first.astimezone(UTC)]
        if not self.hour_restricted:
            instants.append(second.astimezone(UTC))
        return instants

    def _next_in_zone(self, after: datetime, tz: tzinfo) -> datetime:
        after_utc = after.astimezone(UTC)
        cursor = after.astimezone(tz).replace(tzinfo=None) - FOLD_LOOKBACK
        best: datetime | None = None
        while True:
            cursor = self._next_wall(cursor)
            instants = self._instants(cursor, tz)
            for instant in instants:
                if instant > after_utc and (best is None or instant < best):
                    best = instant
            if instants[0] > after_utc:  # first-occurrence instants are monotone in wall time
                break
        assert best is not None
        return best.astimezone(tz)

    @staticmethod
    def _anchor(moment: datetime, tz: tzinfo | None) -> tuple[datetime, tzinfo | None]:
        """Resolve the (aware moment, zone) pair for the tz-aware API, or (naive, None)."""
        if tz is None:
            if moment.tzinfo is None:
                return moment, None
            tz = moment.tzinfo
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=tz)
        return moment, tz

    def next(self, after: datetime, tz: tzinfo | None = None) -> datetime:
        """The earliest firing strictly after ``after``.

        Naive ``after`` without ``tz``: wall-clock arithmetic, naive result. Otherwise the
        expression is evaluated on the wall clock of ``tz`` (default: ``after.tzinfo``) and the
        result is an aware datetime in ``tz``; see README.md for DST rules.
        """
        moment, zone = self._anchor(after, tz)
        if zone is None:
            return self._next_wall(moment)
        return self._next_in_zone(moment, zone)

    def prev(self, before: datetime) -> datetime:
        """The latest selected whole minute strictly before ``before`` (wall clock, same tzinfo)."""
        start = before.replace(second=0, microsecond=0)
        if start == before:
            start -= ONE_MINUTE
        return self._search(start, forward=False)

    def occurrences(self, start: datetime, n: int, tz: tzinfo | None = None) -> list[datetime]:
        """The first ``n`` firings strictly after ``start``."""
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError("n must be a non-negative int")
        out: list[datetime] = []
        current = start
        for _ in range(n):
            current = self.next(current, tz)
            out.append(current)
        return out

    def between(self, start: datetime, end: datetime, tz: tzinfo | None = None) -> list[datetime]:
        """All firings ``t`` with ``start <= t < end``, in order."""
        out: list[datetime] = []
        start, zone = self._anchor(start, tz)
        end, _ = self._anchor(end, zone)
        key = (lambda d: d.astimezone(UTC)) if zone is not None else (lambda d: d)
        if key(start) >= key(end):
            return out
        try:
            current = self.next(start - timedelta(microseconds=1), zone)
            while key(current) < key(end):
                out.append(current)
                current = self.next(current, zone)
        except UnreachableSchedule:
            pass
        return out
