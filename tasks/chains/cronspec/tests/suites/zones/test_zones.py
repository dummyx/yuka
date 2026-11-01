from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from cronspec import CronExpr

NY = ZoneInfo("America/New_York")
BERLIN = ZoneInfo("Europe/Berlin")
TOKYO = ZoneInfo("Asia/Tokyo")
UTC = timezone.utc


def utc(*args):
    return datetime(*args, tzinfo=UTC)


def as_utc(value):
    """PEP 495: ``==`` across zones is always False for ambiguous wall times, so compare instants."""
    if isinstance(value, list):
        return [d.astimezone(UTC) for d in value]
    return value.astimezone(UTC)


def test_naive_without_tz_is_unchanged():
    e = CronExpr.parse("30 2 * * *")
    nxt = e.next(datetime(2026, 3, 8, 0, 0))
    assert nxt == datetime(2026, 3, 8, 2, 30) and nxt.tzinfo is None


def test_aware_result_is_in_the_zone_and_accepts_naive_or_utc_input():
    e = CronExpr.parse("0 9 * * *")
    a = e.next(datetime(2026, 6, 1, 8, 0), tz=TOKYO)
    assert a.tzinfo is TOKYO and a == utc(2026, 6, 1, 0, 0)
    b = e.next(utc(2026, 6, 1, 0, 0), tz=TOKYO)  # 09:00 Tokyo exactly -> strictly after
    assert b == utc(2026, 6, 2, 0, 0) and b.tzinfo is TOKYO
    c = e.next(datetime(2026, 6, 1, 8, 0, tzinfo=TOKYO))  # tz defaults to the input's zone
    assert c == a and c.tzinfo is TOKYO
    assert e.next(utc(2026, 6, 1, 0, 0)) == utc(2026, 6, 1, 9, 0)  # zone defaults to UTC here


def test_spring_forward_gap_fires_once_at_gap_end():
    # 2026-03-08 02:00 EST -> 03:00 EDT in New York
    assert CronExpr.parse("30 2 * * *").next(datetime(2026, 3, 8, 0, 0), tz=NY) == utc(2026, 3, 8, 7, 0)
    assert CronExpr.parse("0 2 * * *").next(datetime(2026, 3, 8, 0, 0), tz=NY) == utc(2026, 3, 8, 7, 0)
    # the next day the job is back at 02:30 wall clock (now EDT)
    after = CronExpr.parse("30 2 * * *").next(utc(2026, 3, 8, 7, 0), tz=NY)
    assert after == utc(2026, 3, 9, 6, 30) and after.hour == 2 and after.minute == 30
    # several minutes in the gap and the gap end collapse into a single firing
    got = CronExpr.parse("*/30 * * * *").occurrences(datetime(2026, 3, 8, 1, 0), 4, tz=NY)
    assert got == [utc(2026, 3, 8, 6, 30), utc(2026, 3, 8, 7, 0), utc(2026, 3, 8, 7, 30), utc(2026, 3, 8, 8, 0)]
    assert [(d.hour, d.minute) for d in got] == [(1, 30), (3, 0), (3, 30), (4, 0)]
    assert all(d.tzinfo is NY for d in got)


def test_fall_back_interval_schedules_fire_twice():
    # 2026-11-01 02:00 EDT -> 01:00 EST in New York
    got = CronExpr.parse("*/30 * * * *").occurrences(datetime(2026, 11, 1, 0, 30), 5, tz=NY)
    assert all(d.tzinfo is NY for d in got)
    assert as_utc(got) == [utc(2026, 11, 1, 5, 0), utc(2026, 11, 1, 5, 30), utc(2026, 11, 1, 6, 0),
                   utc(2026, 11, 1, 6, 30), utc(2026, 11, 1, 7, 0)]
    assert [(d.hour, d.minute, d.fold) for d in got] == [(1, 0, 0), (1, 30, 0), (1, 0, 1), (1, 30, 1), (2, 0, 0)]
    assert len({d.astimezone(UTC) for d in got}) == 5


def test_fall_back_fixed_hour_fires_once():
    e = CronExpr.parse("30 1 * * *")
    first = e.next(datetime(2026, 11, 1, 0, 0), tz=NY)
    assert as_utc(first) == utc(2026, 11, 1, 5, 30) and first.fold == 0
    second = e.next(first)
    assert as_utc(second) == utc(2026, 11, 2, 6, 30) and (second.hour, second.minute) == (1, 30)
    # a restricted hour list is not '*' either
    assert as_utc(CronExpr.parse("30 0-23 * * *").occurrences(datetime(2026, 11, 1, 0, 0), 2, tz=NY)) == \
        [utc(2026, 11, 1, 4, 30), utc(2026, 11, 1, 5, 30)]


def test_between_in_zone_is_half_open_on_instants():
    e = CronExpr.parse("*/30 * * * *")
    start, end = utc(2026, 11, 1, 5, 0), utc(2026, 11, 1, 7, 0)
    got = e.between(start, end, tz=NY)
    assert as_utc(got) == [utc(2026, 11, 1, 5, 0), utc(2026, 11, 1, 5, 30), utc(2026, 11, 1, 6, 0), utc(2026, 11, 1, 6, 30)]
    assert all(d.tzinfo is NY for d in got)
    assert e.between(datetime(2026, 11, 1, 1, 0), datetime(2026, 11, 1, 1, 0), tz=NY) == []


def test_europe_transitions():
    # Berlin: 2026-03-29 02:00 CET -> 03:00 CEST; 2026-10-25 03:00 CEST -> 02:00 CET
    assert CronExpr.parse("0 2 * * *").next(datetime(2026, 3, 28, 12, 0), tz=BERLIN) == utc(2026, 3, 29, 1, 0)
    assert as_utc(CronExpr.parse("30 2 * * *").next(datetime(2026, 10, 25, 0, 0), tz=BERLIN)) == utc(2026, 10, 25, 0, 30)
    nxt = CronExpr.parse("30 2 * * *").next(utc(2026, 10, 25, 0, 30), tz=BERLIN)
    assert as_utc(nxt) == utc(2026, 10, 26, 1, 30) and nxt.tzinfo is BERLIN
    assert as_utc(CronExpr.parse("0 * * * *").between(utc(2026, 10, 24, 23, 0), utc(2026, 10, 25, 2, 0), tz=BERLIN)) == \
        [utc(2026, 10, 24, 23, 0), utc(2026, 10, 25, 0, 0), utc(2026, 10, 25, 1, 0)]


def test_prev_and_matches_unchanged():
    e = CronExpr.parse("*/15 * * * *")
    assert e.prev(datetime(2026, 1, 1, 10, 0)) == datetime(2026, 1, 1, 9, 45)
    aware = e.prev(datetime(2026, 1, 1, 10, 0, tzinfo=NY))
    assert aware.replace(tzinfo=None) == datetime(2026, 1, 1, 9, 45) and aware.tzinfo is NY
    assert e.matches(datetime(2026, 1, 1, 10, 15, tzinfo=NY))
    with pytest.raises(TypeError):
        e.prev(datetime(2026, 1, 1), tz=NY)


def test_weekday_seven_in_ranges_and_steps_means_sunday():
    assert CronExpr.parse("0 0 * * 5-7") == CronExpr.parse("0 0 * * 0,5,6")
    assert CronExpr.parse("0 0 * * 5-7").weekdays == frozenset({0, 5, 6})
    assert CronExpr.parse("0 0 * * 7/1").weekdays == frozenset({0})
    assert CronExpr.parse("0 0 * * 1-7/3").weekdays == frozenset({0, 1, 4})
    assert CronExpr.parse("0 0 * * */7").weekdays == frozenset({0})
    sunday = datetime(2026, 11, 1, 0, 0)
    assert CronExpr.parse("0 0 * * 5-7").matches(sunday)
    assert CronExpr.parse("0 0 * * 6-7").next(datetime(2026, 10, 31, 0, 0)) == sunday
    assert CronExpr.parse("0 0 * * 6-7").next(datetime(2026, 10, 30, 0, 0)) == datetime(2026, 10, 31)
    for text in ("* * * * 0-7", "* * * * 7", "* * * * 0,7", "* * * * 5-7"):
        assert 7 not in CronExpr.parse(text).weekdays
