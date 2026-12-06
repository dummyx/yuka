import time
from datetime import datetime, timedelta, timezone

import pytest
from cronspec import CronError, CronExpr
from cronspec.errors import UnreachableSchedule


def test_next_is_strictly_after_and_whole_minute():
    e = CronExpr.parse("* * * * *")
    assert e.next(datetime(2026, 1, 1, 10, 0)) == datetime(2026, 1, 1, 10, 1)
    assert e.next(datetime(2026, 1, 1, 10, 0, 30)) == datetime(2026, 1, 1, 10, 1)
    assert e.next(datetime(2026, 1, 1, 10, 0, 0, 1)) == datetime(2026, 1, 1, 10, 1)
    daily = CronExpr.parse("30 9 * * *")
    assert daily.next(datetime(2026, 1, 1, 9, 29, 59)) == datetime(2026, 1, 1, 9, 30)
    assert daily.next(datetime(2026, 1, 1, 9, 30)) == datetime(2026, 1, 2, 9, 30)
    assert daily.next(datetime(2026, 1, 31, 12, 0)) == datetime(2026, 2, 1, 9, 30)


def test_next_crosses_months_years_and_weekday_rules():
    assert CronExpr.parse("0 0 1 1 *").next(datetime(2026, 3, 1)) == datetime(2027, 1, 1)
    assert CronExpr.parse("0 12 * * MON").next(datetime(2026, 6, 15, 12, 0)) == datetime(2026, 6, 22, 12, 0)
    # 15th or Sunday: 2026-06-14 is a Sunday
    assert CronExpr.parse("0 0 15 * 0").next(datetime(2026, 6, 10)) == datetime(2026, 6, 14)
    assert CronExpr.parse("0 0 15 * 0").next(datetime(2026, 6, 14)) == datetime(2026, 6, 15)
    assert CronExpr.parse("0 0 31 * *").next(datetime(2026, 2, 1)) == datetime(2026, 3, 31)
    assert CronExpr.parse("0 0 29 2 *").next(datetime(2026, 1, 1)) == datetime(2028, 2, 29)
    assert CronExpr.parse("*/20 */6 * * *").next(datetime(2026, 1, 1, 6, 40)) == datetime(2026, 1, 1, 12, 0)


def test_tzinfo_is_preserved():
    e = CronExpr.parse("0 0 * * *")
    nxt = e.next(datetime(2026, 1, 1, 5, 0, tzinfo=timezone.utc))
    assert nxt == datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc) and nxt.tzinfo is timezone.utc
    assert e.next(datetime(2026, 1, 1, 5, 0)).tzinfo is None


def test_prev_is_strictly_before():
    e = CronExpr.parse("*/15 * * * *")
    assert e.prev(datetime(2026, 1, 1, 10, 0)) == datetime(2026, 1, 1, 9, 45)
    assert e.prev(datetime(2026, 1, 1, 10, 0, 1)) == datetime(2026, 1, 1, 10, 0)
    assert e.prev(datetime(2026, 1, 1, 0, 0)) == datetime(2025, 12, 31, 23, 45)
    assert CronExpr.parse("0 0 29 2 *").prev(datetime(2026, 1, 1)) == datetime(2024, 2, 29)
    assert CronExpr.parse("0 0 1 1 *").prev(datetime(2026, 1, 1)) == datetime(2025, 1, 1)


def test_occurrences():
    e = CronExpr.parse("0 9 * * MON-FRI")
    got = e.occurrences(datetime(2026, 6, 12, 10, 0), 4)  # Friday after 09:00
    assert got == [datetime(2026, 6, 15, 9), datetime(2026, 6, 16, 9), datetime(2026, 6, 17, 9), datetime(2026, 6, 18, 9)]
    assert e.occurrences(datetime(2026, 6, 12), 0) == []
    for bad in (-1, 1.0, True, "2", None):
        with pytest.raises(ValueError):
            e.occurrences(datetime(2026, 6, 12), bad)


def test_between_is_half_open():
    e = CronExpr.parse("*/30 * * * *")
    start, end = datetime(2026, 1, 1, 10, 0), datetime(2026, 1, 1, 11, 0)
    assert e.between(start, end) == [datetime(2026, 1, 1, 10, 0), datetime(2026, 1, 1, 10, 30)]
    assert e.between(datetime(2026, 1, 1, 10, 0, 1), end) == [datetime(2026, 1, 1, 10, 30)]
    assert e.between(start, start) == [] and e.between(end, start) == []
    assert e.between(start, start + timedelta(minutes=1)) == [start]
    assert CronExpr.parse("0 0 30 2 *").between(start, datetime(2027, 1, 1)) == []


def test_unreachable_schedules_raise_quickly():
    for text in ("0 0 30 2 *", "0 0 31 2 *", "0 0 31 4,6,9,11 *", "0 0 30 FEB *"):
        e = CronExpr.parse(text)
        t0 = time.perf_counter()
        with pytest.raises(UnreachableSchedule):
            e.next(datetime(2026, 1, 1))
        with pytest.raises(UnreachableSchedule):
            e.prev(datetime(2026, 1, 1))
        with pytest.raises(UnreachableSchedule):
            e.occurrences(datetime(2026, 1, 1), 1)
        assert time.perf_counter() - t0 < 5.0
    assert issubclass(UnreachableSchedule, CronError)
    # 29 February with a weekday restriction is reachable (OR rule), and across the 2100 gap
    assert CronExpr.parse("0 0 29 2 *").next(datetime(2096, 3, 1)) == datetime(2104, 2, 29)


def test_leap_day_search_is_fast():
    e = CronExpr.parse("0 0 29 2 *")
    t0 = time.perf_counter()
    assert e.occurrences(datetime(2026, 1, 1), 5) == [datetime(y, 2, 29) for y in (2028, 2032, 2036, 2040, 2044)]
    assert time.perf_counter() - t0 < 2.0
