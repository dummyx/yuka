"""``CronExpr``: a parsed five-field cron expression. Public API of the package."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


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

    @classmethod
    def parse(cls, text: str) -> CronExpr:
        raise NotImplementedError

    def matches(self, dt: datetime) -> bool:
        raise NotImplementedError
