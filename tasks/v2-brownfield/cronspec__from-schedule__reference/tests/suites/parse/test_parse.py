from datetime import datetime, timezone

import pytest
from cronspec import CronError, CronExpr
from cronspec.errors import CronParseError
from cronspec.fields import parse_field


def test_field_items_ranges_and_steps():
    assert parse_field("*", 0, 59) == frozenset(range(60))
    assert parse_field("5", 0, 59) == frozenset({5})
    assert parse_field("1-3", 0, 59) == frozenset({1, 2, 3})
    assert parse_field("1,3,5", 0, 59) == frozenset({1, 3, 5})
    assert parse_field("*/15", 0, 59) == frozenset({0, 15, 30, 45})
    assert parse_field("10-20/5", 0, 59) == frozenset({10, 15, 20})
    assert parse_field("50/3", 0, 59) == frozenset({50, 53, 56, 59})
    assert parse_field("1-3,10,*/30", 0, 59) == frozenset({0, 1, 2, 3, 10, 30})


def test_field_names_are_case_insensitive():
    from cronspec.fields import MONTH_NAMES, WEEKDAY_NAMES

    assert parse_field("JAN,mar", 1, 12, MONTH_NAMES) == frozenset({1, 3})
    assert parse_field("Oct-Dec", 1, 12, MONTH_NAMES) == frozenset({10, 11, 12})
    assert parse_field("mon-fri", 0, 6, WEEKDAY_NAMES, "weekday") == frozenset({1, 2, 3, 4, 5})
    assert parse_field("mon-fri/2", 0, 6, WEEKDAY_NAMES, "weekday") == frozenset({1, 3, 5})


@pytest.mark.parametrize("bad", ["", "60", "1-60", "10-5", "*/0", "*/-1", "*/x", "1,,2", "1-", "a", "1.5", "5 10", "*/", "**"])
def test_invalid_fields(bad):
    with pytest.raises(CronParseError):
        parse_field(bad, 0, 59, None, "minute")
    assert issubclass(CronParseError, CronError)


def test_parse_five_fields_and_whitespace():
    e = CronExpr.parse("  */15 9-17 1,15 * MON-FRI\t")
    assert e.minutes == frozenset({0, 15, 30, 45})
    assert e.hours == frozenset(range(9, 18))
    assert e.days == frozenset({1, 15})
    assert e.months == frozenset(range(1, 13))
    assert e.weekdays == frozenset({1, 2, 3, 4, 5})
    assert e.day_restricted and e.weekday_restricted
    assert e.text == "*/15 9-17 1,15 * MON-FRI" and str(e) == e.text
    assert CronExpr.parse("0\t0  *   * *") == CronExpr.parse("0 0 * * *")


@pytest.mark.parametrize("bad", ["", "* * * *", "* * * * * *", "60 * * * *", "* 24 * * *", "* * 0 * *", "* * 32 * *",
                                 "* * * 13 *", "* * * * 8", "* * * * MOON", "@reboot", "@daily extra", "a b c d e"])
def test_invalid_expressions(bad):
    with pytest.raises(CronParseError):
        CronExpr.parse(bad)


def test_non_string_is_type_error():
    with pytest.raises(TypeError):
        CronExpr.parse(None)
    with pytest.raises(TypeError):
        CronExpr.parse(5)


@pytest.mark.parametrize("macro,expansion", [("@yearly", "0 0 1 1 *"), ("@annually", "0 0 1 1 *"), ("@monthly", "0 0 1 * *"),
                                             ("@weekly", "0 0 * * 0"), ("@daily", "0 0 * * *"), ("@midnight", "0 0 * * *"),
                                             ("@hourly", "0 * * * *"), ("@DAILY", "0 0 * * *")])
def test_macros(macro, expansion):
    e = CronExpr.parse(macro)
    assert e == CronExpr.parse(expansion)
    assert e.text == expansion


def test_restriction_flags_and_equality_ignore_text():
    assert not CronExpr.parse("* * * * *").day_restricted
    assert not CronExpr.parse("* * * * *").weekday_restricted
    assert CronExpr.parse("* * */1 * *").day_restricted  # only a bare '*' is unrestricted
    assert CronExpr.parse("* * 1-31 * 0-6").weekday_restricted
    a, b = CronExpr.parse("0 12 * * 1,3"), CronExpr.parse("0 12 * * MON,WED")
    assert a == b and hash(a) == hash(b)
    assert a != CronExpr.parse("0 12 * * 1,3,5")
    assert CronExpr.parse("0 0 * * 7") == CronExpr.parse("0 0 * * 0")
    assert CronExpr.parse("0 0 * * 7").weekdays == frozenset({0})


def test_matches_minute_hour_month_and_ignores_seconds():
    e = CronExpr.parse("30 9 * 6 *")
    assert e.matches(datetime(2026, 6, 15, 9, 30))
    assert e.matches(datetime(2026, 6, 15, 9, 30, 59, 999999))
    assert e.matches(datetime(2026, 6, 15, 9, 30, tzinfo=timezone.utc))
    assert not e.matches(datetime(2026, 6, 15, 9, 31))
    assert not e.matches(datetime(2026, 6, 15, 10, 30))
    assert not e.matches(datetime(2026, 7, 15, 9, 30))


def test_day_rule_is_or_when_both_restricted():
    # 2026-06-15 is a Monday; 2026-06-14 a Sunday
    both = CronExpr.parse("0 0 15 * 0")  # 15th OR Sunday
    assert both.matches(datetime(2026, 6, 15))
    assert both.matches(datetime(2026, 6, 14))
    assert not both.matches(datetime(2026, 6, 16))
    dom_only = CronExpr.parse("0 0 15 * *")
    assert dom_only.matches(datetime(2026, 6, 15)) and not dom_only.matches(datetime(2026, 6, 14))
    dow_only = CronExpr.parse("0 0 * * 0")
    assert dow_only.matches(datetime(2026, 6, 14)) and not dow_only.matches(datetime(2026, 6, 15))
    weekdays = CronExpr.parse("0 0 * * MON-FRI")
    assert weekdays.matches(datetime(2026, 6, 15)) and not weekdays.matches(datetime(2026, 6, 13))
