"""Spec-derived probes for the cronspec chain: checks of stated behaviour the hidden suites do not make.

Every check follows from a sentence of tasks/chains/cronspec/steps/{parse,schedule,zones}/instruction.md. Two kinds:
targeted checks (one call or one short scenario each) and random expressions, instants and zones that are compared
with a small model of the package written here from the instructions (it does not import the reference). Check names
are `<step>/<behaviour>/<case>`; the random ones are `<step>/model/<aspect>`. A check carries the name of the step
whose instruction states it and is run at that step and at every later one.

Left alone, because the instructions leave them open:

- how `parse_field` learns that it parses the weekday field (so `7` is only checked through `CronExpr.parse`), and
  `a/n` in the weekday field (whether "the field's maximum" is 6 or 7)
- numbers with a sign, leading zeros, inner spaces or non-ASCII decimal digits (a character such as `²`, which is a
  digit and no number, must still be refused with `CronParseError`); whitespace around a macro; a `7` as the start
  of a range (`7-5`); building a `CronExpr` without `parse`
- `7` in a range or a step of the weekday field before `zones` (the bug the chain plants until then)
- `occurrences(start, 0)` of an expression that never matches; which error wins when `n` is bad and the expression
  never matches; comparing an expression with something that is not one
- a naive datetime given with `tz` that names a skipped or a repeated wall-clock time; `between` with two aware
  datetimes of different zones and no `tz`; `tz` passed by position
- dates near `datetime.min` and `datetime.max`

One check is in a behaviour group of its own because the reference fails it at `zones` (see docs/tsubame.md):
`parse/equality_hour_star`. The `parse` step states that two expressions are equal when their five sets and two
flags are equal; the reference's `zones` snapshot adds the hour flag of the fold rule to the comparison, so
`0 * * * *` and `0 0-23 * * *` stop being equal there.

    python -I scripts/probes/probe_cronspec.py <workspace> parse|schedule|zones   ->  JSON {"checks": {...}, "error": ...}
"""
from __future__ import annotations

import json
import os
import random
import signal
import sys
import time
from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

CHECKS: dict[str, bool] = {}
NOTES: dict[str, str] = {}
STEPS = ["parse", "schedule", "zones"]
C = E = F = None  # the package under test, its errors module and its fields module; set in main()
MIN = timedelta(minutes=1)
DAY = timedelta(days=1)


class _Timeout(BaseException):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def check(name: str, fn, seconds: float = 10) -> None:
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        CHECKS[name] = bool(fn())
    except _Timeout:
        CHECKS[name] = False
        NOTES[name] = f"not finished after {seconds:g} s"
    except BaseException:  # noqa: BLE001 - any escape from the code under test is a failed check
        CHECKS[name] = False
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def batch(prefix: str, aspects: list[str], fn, seconds: float = 45) -> None:
    """One timed pass that settles several checks: `fn` returns {aspect: bool}."""
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        res = fn()
        for a in aspects:
            CHECKS[f"{prefix}/{a}"] = bool(res.get(a, False))
    except _Timeout:
        for a in aspects:
            CHECKS[f"{prefix}/{a}"] = False
            NOTES[f"{prefix}/{a}"] = f"not finished after {seconds:g} s"
    except BaseException as exc:  # noqa: BLE001
        for a in aspects:
            CHECKS[f"{prefix}/{a}"] = False
            NOTES[f"{prefix}/{a}"] = f"{type(exc).__name__} outside a guarded call"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def raises(exc, fn) -> bool:
    try:
        fn()
    except exc:
        return True
    except _Timeout:
        raise
    except BaseException:  # noqa: BLE001
        return False
    return False


def P(text):
    return C.CronExpr.parse(text)


def bad(text) -> bool:
    return raises(E.CronParseError, lambda: P(text))


def field_of(text: str, index: int) -> frozenset:
    """The set `CronExpr.parse` gives field `index` when it is `text` and the others are `*`."""
    parts = ["*"] * 5
    parts[index] = text
    e = P(" ".join(parts))
    return (e.minutes, e.hours, e.days, e.months, e.weekdays)[index]


def bad_field(text: str, index: int) -> bool:
    parts = ["*"] * 5
    parts[index] = text
    return bad(" ".join(parts))


def dt(*a, **k) -> datetime:
    return datetime(*a, **k)


def utc(*a) -> datetime:
    return datetime(*a, tzinfo=UTC)


def inst(value):
    """Instants of aware results, for comparison across zones."""
    if isinstance(value, list):
        return [d.astimezone(UTC) for d in value]
    return value.astimezone(UTC)


# --- a model of the package, written from the three instructions ------------------------------------------------

class MErr(Exception):
    """The model rejects the text."""


class MNever(Exception):
    """The model's expression never matches."""


MONTHS = {n: i for i, n in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
WDAYS = {n: i for i, n in enumerate("sun mon tue wed thu fri sat".split())}
SPECS = [(0, 59, None), (0, 23, None), (1, 31, None), (1, 12, MONTHS), (0, 6, WDAYS)]
MDAYS = [0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]   # the most days a month can have


def m_value(tok: str, lo: int, hi: int, names) -> int:
    if names and tok.lower() in names:
        return names[tok.lower()]
    if not (tok.isascii() and tok.isdigit()):
        raise MErr(tok)
    v = int(tok)
    if not lo <= v <= hi:
        raise MErr(tok)
    return v


def m_field(text: str, lo: int, hi: int, names) -> frozenset:
    """No `7` for Sunday here: the random texts never use it."""
    if text == "":
        raise MErr("empty field")
    out: set[int] = set()
    for item in text.split(","):
        if item == "" or item.count("/") > 1:
            raise MErr(item)
        base, slash, step = item.partition("/")
        n = 1
        if slash:
            if not (step.isascii() and step.isdigit()) or int(step) < 1:
                raise MErr(item)
            n = int(step)
        if base == "*":
            a, b = lo, hi
        elif "-" in base:
            ends = base.split("-")
            if len(ends) != 2:
                raise MErr(item)
            a, b = m_value(ends[0], lo, hi, names), m_value(ends[1], lo, hi, names)
            if a > b:
                raise MErr(item)
        else:
            a = m_value(base, lo, hi, names)
            b = hi if slash else a
        out.update(range(a, b + 1, n))
    return frozenset(out)


class M:
    """The model's expression."""

    def __init__(self, text: str):
        parts = [p for p in text.strip(" \t").replace("\t", " ").split(" ") if p != ""]
        if len(parts) != 5:
            raise MErr("fields")
        self.parts = parts
        self.sets = [m_field(p, *SPECS[i]) for i, p in enumerate(parts)]
        self.minutes, self.hours, self.days, self.months, self.weekdays = self.sets
        self.day_restricted = parts[2] != "*"
        self.weekday_restricted = parts[4] != "*"
        self.hour_star = parts[1] == "*"

    def key(self):
        return (*self.sets, self.day_restricted, self.weekday_restricted)

    def day_ok(self, d: date) -> bool:
        if d.month not in self.months:
            return False
        dom = d.day in self.days
        dow = (d.weekday() + 1) % 7 in self.weekdays
        if self.day_restricted and self.weekday_restricted:
            return dom or dow
        return dom and dow

    def matches(self, t: datetime) -> bool:
        return t.minute in self.minutes and t.hour in self.hours and self.day_ok(t.date())

    def reachable(self) -> bool:
        if self.weekday_restricted or not self.day_restricted:
            return True   # some weekday of every selected month is selected (alone, or through the either-rule)
        return any(d <= MDAYS[m] for m in self.months for d in self.days)

    def first_at_or_after(self, t: datetime) -> datetime:
        """Earliest selected whole minute >= the whole minute `t` (naive)."""
        if not self.reachable():
            raise MNever()
        hours, minutes = sorted(self.hours), sorted(self.minutes)
        d, first = t.date(), True
        while True:
            if self.day_ok(d):
                for h in hours:
                    if first and h < t.hour:
                        continue
                    for m in minutes:
                        if first and h == t.hour and m < t.minute:
                            continue
                        return datetime(d.year, d.month, d.day, h, m)
            d, first = d + DAY, False

    def last_at_or_before(self, t: datetime) -> datetime:
        if not self.reachable():
            raise MNever()
        hours, minutes = sorted(self.hours, reverse=True), sorted(self.minutes, reverse=True)
        d, first = t.date(), True
        while True:
            if self.day_ok(d):
                for h in hours:
                    if first and h > t.hour:
                        continue
                    for m in minutes:
                        if first and h == t.hour and m > t.minute:
                            continue
                        return datetime(d.year, d.month, d.day, h, m)
            d, first = d - DAY, False

    def next(self, after: datetime) -> datetime:
        return self.first_at_or_after(after.replace(second=0, microsecond=0) + MIN)

    def prev(self, before: datetime) -> datetime:
        floor = before.replace(second=0, microsecond=0)
        return self.last_at_or_before(floor - MIN if floor == before else floor)

    def between(self, start: datetime, end: datetime, cap: int = 400) -> list[datetime] | None:
        """Selected minutes in [start, end); None when there are more than `cap`."""
        out: list[datetime] = []
        if start >= end or not self.reachable():
            return out
        floor = start.replace(second=0, microsecond=0)
        t = self.first_at_or_after(floor if floor == start else floor + MIN)
        while t < end:
            out.append(t)
            if len(out) > cap:
                return None
            t = self.first_at_or_after(t + MIN)
        return out

    # --- zones ---

    def wall_instants(self, wall: datetime, tz) -> list[datetime]:
        """UTC instants at which the selected wall-clock minute `wall` (naive) fires in `tz`."""
        seen = []
        for fold in (0, 1):
            u = wall.replace(tzinfo=tz, fold=fold).astimezone(UTC)
            if u.astimezone(tz).replace(tzinfo=None) == wall and u not in seen:
                seen.append(u)
        seen.sort()
        if len(seen) == 2:   # the minute occurs twice
            return seen if self.hour_star else seen[:1]
        if seen:
            return seen
        u = wall.replace(tzinfo=tz, fold=0).astimezone(UTC)   # the minute does not exist: the first instant after the gap
        while u.astimezone(tz).replace(tzinfo=None) < wall:
            u += MIN
        while (u - MIN).astimezone(tz).replace(tzinfo=None) >= wall:
            u -= MIN
        return [u]

    def z_next(self, after: datetime, tz, k: int = 1) -> list[datetime]:
        """The first `k` firing instants (UTC) strictly after the aware `after`, on the wall clock of `tz`."""
        after = after.astimezone(UTC)
        cursor = after.astimezone(tz).replace(tzinfo=None).replace(second=0, microsecond=0) - timedelta(hours=26)
        found: set[datetime] = set()
        for _ in range(200000):
            wall = self.first_at_or_after(cursor)
            cursor = wall + MIN
            found.update(u for u in self.wall_instants(wall, tz) if u > after)
            if len(found) >= k:
                kth = sorted(found)[k - 1]
                if wall >= kth.astimezone(tz).replace(tzinfo=None) + timedelta(hours=26):
                    break
        return sorted(found)[:k]

    def z_between(self, start: datetime, end: datetime, tz) -> list[datetime]:
        start, end = start.astimezone(UTC), end.astimezone(UTC)
        if start >= end or not self.reachable():
            return []
        cursor = start.astimezone(tz).replace(tzinfo=None).replace(second=0, microsecond=0) - timedelta(hours=26)
        stop = end.astimezone(tz).replace(tzinfo=None) + timedelta(hours=26)
        found: set[datetime] = set()
        while True:
            wall = self.first_at_or_after(cursor)
            if wall > stop:
                break
            cursor = wall + MIN
            found.update(u for u in self.wall_instants(wall, tz) if start <= u < end)
        return sorted(found)


# --- random texts -----------------------------------------------------------------------------------------------

def render(rng, v: int, index: int) -> str:
    names = SPECS[index][2]
    if names and rng.random() < 0.4:
        name = next(k for k, x in names.items() if x == v)
        return rng.choice([name, name.upper(), name.capitalize()])
    return str(v)


def gen_item(rng, index: int) -> str:
    lo, hi, _ = SPECS[index]
    kind = rng.choice(["star", "value", "value", "range", "range", "star_step", "range_step", "from_step"])
    if kind == "from_step" and index == 4:
        kind = "range_step"   # `a/n` in the weekday field is left open
    a, b = sorted((rng.randint(lo, hi), rng.randint(lo, hi)))
    n = rng.choice([1, 2, 3, 5, 7, 10, 15, hi + 3])
    if kind == "star":
        return "*"
    if kind == "value":
        return render(rng, a, index)
    if kind == "range":
        return f"{render(rng, a, index)}-{render(rng, b, index)}"
    if kind == "star_step":
        return f"*/{n}"
    if kind == "range_step":
        return f"{render(rng, a, index)}-{render(rng, b, index)}/{n}"
    return f"{render(rng, a, index)}/{n}"


FAULTS = ["high", "low", "reversed", "zero_step", "empty_item", "unknown_name", "foreign_name", "garbage"]
GARBAGE = ["1-2-3", "*/2/3", "1.5", "-", "*-3", "/3", "5-", "3/", "x", "?", "L", "1/2/3", "*/x", "**", "1--2", "*/-1"]


def gen_fault(rng, index: int) -> str:
    lo, hi, names = SPECS[index]
    kind = rng.choice(FAULTS)
    top = hi + 2 if index == 4 else hi + 1   # 7 is Sunday in the weekday field
    if kind == "low" and lo == 0:
        kind = "high"
    if kind == "foreign_name" and index in (0, 1, 2):
        return rng.choice(["jan", "mon", "sun", "dec"])
    if kind == "high":
        return rng.choice([str(top), f"{lo}-{top}", f"{top + 5}/2", f"{lo},{top + 20}"])
    if kind == "low":
        return rng.choice(["0", f"0-{hi}", "0/3"])
    if kind == "reversed":
        a, b = rng.sample(range(lo, hi + 1), 2)
        a, b = max(a, b), min(a, b)
        return rng.choice([f"{a}-{b}", f"{render(rng, a, index)}-{render(rng, b, index)}", f"{a}-{b}/2"])
    if kind == "zero_step":
        return rng.choice(["*/0", f"{lo}/0", f"{lo}-{hi}/0", "*/00"])
    if kind == "empty_item":
        return rng.choice([f"{lo},", f",{lo}", f"{lo},,{hi}", ","])
    if kind == "unknown_name":
        return rng.choice(["foo", "janu", "monday", "xyz-3"])
    if kind == "foreign_name":
        return rng.choice(["mon", "sat"]) if index == 3 else rng.choice(["jan", "dec"])
    return rng.choice(GARBAGE)


def gen_field(rng, index: int, fault: bool = False) -> str:
    items = [gen_item(rng, index) for _ in range(rng.choice([1, 1, 1, 2, 3]))]
    if fault:
        items[rng.randrange(len(items))] = gen_fault(rng, index)
    return ",".join(items)


def gen_text(rng, p_fault: float = 0.0) -> str:
    faulty = rng.random() < p_fault
    wrong = rng.randrange(5) if faulty else -1
    fields = [gen_field(rng, i, i == wrong) for i in range(5)]
    if faulty and rng.random() < 0.15:
        fields = fields[:4] if rng.random() < 0.5 else fields + ["*"]
    seps = [rng.choice([" ", " ", "  ", "\t", " \t", "\t\t "]) for _ in range(len(fields) - 1)]
    body = "".join(f + s for f, s in zip(fields, [*seps, ""], strict=True))
    return rng.choice(["", "", " ", "\t", "  "]) + body + rng.choice(["", "", " ", "\t "])


def gen_schedule_text(rng) -> str:
    """Expressions that fire often enough for the comparison to stay cheap for any implementation."""
    minute = gen_field(rng, 0)
    hour = gen_field(rng, 1)
    day = "*" if rng.random() < 0.5 else rng.choice(["1-15", "*/3", "1,10,20,31", "28-31", "15-31/2", "5/4"])
    month = "*" if rng.random() < 0.6 else rng.choice(["*/2", "jan-jun", "2,4,6,9,11", "MAR/3", "6-12"])
    wday = "*" if rng.random() < 0.5 else gen_field(rng, 4)
    return " ".join([minute, hour, day, month, wday])


SPARSE = ["0 0 29 2 *", "0 0 31 * *", "30 6 31 1,3 mon", "0 12 30 2 *", "*/7 3 * feb,jun sat", "15 4 1 1 *",
          "0 0 29 feb sun", "59 23 31 12 *", "0 0 31 4,6 *", "0 0 30 2 fri", "5 5 5 5 5", "0 0 31 2,4,6,9,11 *"]


def random_instant(rng, m: M) -> datetime:
    base = datetime(2024, 1, 1) + timedelta(minutes=rng.randrange(8 * 366 * 1440))
    r = rng.random()
    if r < 0.3:
        return base
    if r < 0.6:
        return base.replace(second=rng.randrange(60), microsecond=rng.choice([0, 1, 500000, 999999]))
    try:
        hit = m.next(base)   # exactly on a selected minute, or just beside it
    except MNever:
        return base
    return rng.choice([hit, hit, hit + timedelta(seconds=1), hit - timedelta(microseconds=1), hit + timedelta(microseconds=1)])


# --- parse ------------------------------------------------------------------------------------------------------

def parse_checks() -> None:
    p = "parse"
    pf = F.parse_field
    check(f"{p}/field_general/star_step_from_lo", lambda: pf("*/5", 3, 20) == frozenset({3, 8, 13, 18}))
    check(f"{p}/field_general/from_to_hi", lambda: pf("18/1", 3, 20) == frozenset({18, 19, 20}))
    check(f"{p}/field_general/below_lo", lambda: raises(E.CronParseError, lambda: pf("2", 3, 20)))
    check(f"{p}/field_general/above_hi", lambda: raises(E.CronParseError, lambda: pf("21", 3, 20)))
    check(f"{p}/field_general/custom_names", lambda: pf("lo-hi", 0, 9, {"lo": 2, "hi": 4}) == frozenset({2, 3, 4})
          and pf("HI/2", 0, 9, {"lo": 2, "hi": 4}) == frozenset({4, 6, 8}))
    check(f"{p}/field_general/frozenset", lambda: isinstance(pf("1-3", 0, 59), frozenset) and isinstance(pf("*", 0, 5), frozenset))

    for name, text, index, want in [
        ("day_from", "28/2", 2, {28, 30}), ("month_from_name", "nov/1", 3, {11, 12}), ("hour_from", "20/1", 1, {20, 21, 22, 23}),
        ("big_step_from", "5/100", 0, {5}), ("big_step_star", "*/100", 0, {0}), ("big_step_range", "1-5/100", 2, {1}),
        ("one_value_range", "10-10/3", 0, {10}), ("range_ends", "0-59/59", 0, {0, 59}), ("star_59", "*/59", 0, {0, 59}),
        ("star_60", "*/60", 0, {0}), ("day_star_step", "*/10", 2, {1, 11, 21, 31}), ("month_star_step", "*/5", 3, {1, 6, 11}),
        ("hour_star_step", "*/7", 1, {0, 7, 14, 21}), ("day_range_step", "10-20/4", 2, {10, 14, 18}),
        ("list_of_steps", "*/30,5/50,58-59", 0, {0, 30, 5, 55, 58, 59}),
    ]:
        check(f"{p}/step_semantics/{name}", lambda text=text, index=index, want=want: field_of(text, index) == frozenset(want))

    for name, text, index, want in [
        ("month_name_number", "jan-6", 3, {1, 2, 3, 4, 5, 6}), ("month_number_name", "2-APR", 3, {2, 3, 4}),
        ("month_name_step", "feb/5", 3, {2, 7, 12}), ("month_mixed_list", "jan,3,May", 3, {1, 3, 5}),
        ("weekday_name_number", "mon-5", 4, {1, 2, 3, 4, 5}), ("weekday_number_name_step", "1-fri/2", 4, {1, 3, 5}),
        ("weekday_mixed_list", "tue,4", 4, {2, 4}), ("weekday_mixed_case", "SuN", 4, {0}),
        ("weekday_full_range", "sun-sat", 4, {0, 1, 2, 3, 4, 5, 6}), ("month_full_range", "JAN-DEC/11", 3, {1, 12}),
    ]:
        check(f"{p}/names_anywhere/{name}", lambda text=text, index=index, want=want: field_of(text, index) == frozenset(want))

    for name, text, index in [("weekday_in_month", "mon", 3), ("month_in_weekday", "jan", 4), ("name_in_minute", "jan", 0),
                              ("name_in_hour", "sun", 1), ("name_in_day", "mon", 2), ("long_month", "janu", 3),
                              ("long_weekday", "monday", 4), ("half_range", "1-fox", 3)]:
        check(f"{p}/names_scope/{name}", lambda text=text, index=index: bad_field(text, index))

    for i, text in enumerate(["1-2-3", "*/2/3", "1/2/3", "*-5", "5-*", "/5", "-", "1--3", "*5", "5*", "1/", "-5", "5-", ",5",
                              "5,", ",", "*/1.5", "1e1", "*/*", "1/*", "0x1f", "\u00b2", "*/\u00b2", "1-\u00b2"]):
        check(f"{p}/syntax_bad/{i:02d}", lambda text=text: bad_field(text, 0))

    for name, text, index in [("minute_range_high", "0-60", 0), ("hour_from_high", "24/2", 1), ("hour_range_high", "0-24", 1),
                              ("day_range_low", "0-5", 2), ("day_range_high", "1-32", 2), ("day_from_low", "0/5", 2),
                              ("month_low", "0", 3), ("month_name_high", "nov-13", 3), ("month_reversed_names", "dec-jan", 3),
                              ("weekday_reversed_names", "fri-mon", 4), ("day_reversed", "31-1", 2), ("step_zero_from", "5/0", 0),
                              ("step_zero_range", "1-5/0", 0), ("step_negative", "*/-2", 0), ("step_double_zero", "*/00", 0),
                              ("weekday_high", "9", 4), ("weekday_range_high", "5-8", 4)]:
        check(f"{p}/range_errors/{name}", lambda text=text, index=index: bad_field(text, index))
    check(f"{p}/range_errors/equal_ends_ok", lambda: field_of("5-5", 0) == frozenset({5}) and field_of("sat-sat", 4) == frozenset({6}))

    check(f"{p}/separators/newline_inside", lambda: bad("0 0 *\n* *"))
    check(f"{p}/separators/formfeed_inside", lambda: bad("0 0\f* * *"))
    check(f"{p}/separators/nbsp_inside", lambda: bad("0 0 * * *"))
    check(f"{p}/separators/commas", lambda: bad("0,0,*,*,*"))
    check(f"{p}/separators/trailing_newline_ok", lambda: P("0 0 * * *\n") == P("0 0 * * *"))
    check(f"{p}/separators/outer_whitespace_ok", lambda: P("\n\t 0 0 * * * \r\n") == P("0 0 * * *"))
    check(f"{p}/separators/blank", lambda: bad("   ") and bad("\t"))

    for name, value in [("bytes", b"* * * * *"), ("bytearray", bytearray(b"* * * * *")), ("list", ["*"] * 5),
                        ("tuple", ("0", "0", "*", "*", "*")), ("float", 1.5)]:
        check(f"{p}/non_str/{name}", lambda value=value: raises(TypeError, lambda: P(value)))
    check(f"{p}/non_str/expression", lambda: raises(TypeError, lambda: P(P("* * * * *"))))

    class Text(str):
        pass
    check(f"{p}/non_str/str_subclass_ok", lambda: P(Text("0 0 * * *")) == P("0 0 * * *"))

    for macro, expansion in [("@Yearly", "0 0 1 1 *"), ("@ANNUALLY", "0 0 1 1 *"), ("@Monthly", "0 0 1 * *"), ("@weeKLY", "0 0 * * 0"),
                             ("@Midnight", "0 0 * * *"), ("@HOURLY", "0 * * * *")]:
        check(f"{p}/macros/{macro[1:].lower()}", lambda macro=macro, expansion=expansion: P(macro) == P(expansion)
              and P(macro).text == expansion and str(P(macro)) == expansion)
    check(f"{p}/macros/flags", lambda: P("@weekly").weekday_restricted is True and P("@weekly").day_restricted is False
          and P("@monthly").day_restricted is True and P("@monthly").weekday_restricted is False
          and P("@hourly").hours == frozenset(range(24)))
    for i, text in enumerate(["@", "@dailyy", "@ daily", "daily", "@yearly @yearly", "@every 5m", "0 0 * * @weekly", "@@daily"]):
        check(f"{p}/macros/unknown_{i}", lambda text=text: bad(text))

    check(f"{p}/flags/weekday_star_step", lambda: P("* * * * */1").weekday_restricted is True)
    check(f"{p}/flags/day_full_range", lambda: P("* * 1-31 * *").day_restricted is True)
    check(f"{p}/flags/day_from_step", lambda: P("* * 1/1 * *").day_restricted is True)
    check(f"{p}/flags/tabs", lambda: P("0\t0\t*\t*\t*").day_restricted is False and P("0\t0\t*\t*\t*").weekday_restricted is False)
    check(f"{p}/flags/one_each", lambda: P("0 0 * * 1").day_restricted is False and P("0 0 1 * *").weekday_restricted is False)
    check(f"{p}/flags/sets_are_frozensets", lambda: all(
        isinstance(s, frozenset) and all(type(v) is int for v in s)
        for e in (P("*/15 9-17 1,15 jan-mar MON-FRI"), P("@daily"))
        for s in (e.minutes, e.hours, e.days, e.months, e.weekdays)))

    check(f"{p}/text/single_spaces", lambda: P(" 0\t\t5   * *  mon ").text == "0 5 * * mon" and str(P(" 0\t\t5   * *  mon ")) == "0 5 * * mon")
    check(f"{p}/text/case_kept", lambda: P("0 0 1 JAN *").text == "0 0 1 JAN *")
    check(f"{p}/text/not_normalised", lambda: P("0 0 * * 0").text != P("0 0 * * sun").text and P("0 0 * * 0") == P("0 0 * * sun"))

    check(f"{p}/equality/steps_and_lists", lambda: P("*/15 * * * *") == P("0,15,30,45 * * * *"))
    check(f"{p}/equality/names", lambda: P("0 0 1 jan *") == P("0 0 1 1 *") and P("0 0 * * MON-wed") == P("0 0 * * 1,2,3"))
    check(f"{p}/equality/day_flag_differs", lambda: P("0 0 * * *") != P("0 0 1-31 * *"))
    check(f"{p}/equality/weekday_flag_differs", lambda: P("0 0 * * *") != P("0 0 * * 0-6") and P("0 0 * * *") != P("0 0 * * */1"))
    check(f"{p}/equality/fields_not_swapped", lambda: P("5 0 * * *") != P("0 5 * * *"))
    check(f"{p}/equality/set_dedupes", lambda: len({P("@daily"), P("0 0 * * *"), P("0\t0 * * *"), P("0 0 * * 1")}) == 2)
    check(f"{p}/equality_hour_star/range", lambda: P("0 * * * *") == P("0 0-23 * * *") and hash(P("0 * * * *")) == hash(P("0 0-23 * * *")))
    check(f"{p}/equality_hour_star/step", lambda: P("0 */1 * * *") == P("0 * * * *"))

    for i, text in enumerate(["* * ? * *", "* * * * ?", "* * L * *", "* * 15W * *", "* * * * 1#2", "0 0 0 * * *", "0 0 * * * 2026",
                              "* * * * 1L", "*/5 * * * * *", "* * LW * *"]):
        check(f"{p}/extensions_rejected/{i}", lambda text=text: bad(text))

    # 2026-06-12 Fri, 13 Sat, 14 Sun, 15 Mon, 16 Tue, 17 Wed; 2026-07-05 Sun, 2026-07-15 Wed
    check(f"{p}/day_rule/star_step_day_is_restricted", lambda: P("0 0 */1 * 1").matches(dt(2026, 6, 16)))
    check(f"{p}/day_rule/full_range_day_is_restricted", lambda: P("0 0 1-31 * mon").matches(dt(2026, 6, 17)))
    check(f"{p}/day_rule/weekday_only", lambda: not P("0 0 * * 1").matches(dt(2026, 6, 16)) and P("0 0 * * 1").matches(dt(2026, 6, 15)))
    check(f"{p}/day_rule/either", lambda: P("0 0 13 * 5").matches(dt(2026, 6, 13)) and P("0 0 13 * 5").matches(dt(2026, 6, 12))
          and not P("0 0 13 * 5").matches(dt(2026, 6, 14)))
    check(f"{p}/day_rule/month_still_required", lambda: not P("0 0 15 7 0").matches(dt(2026, 6, 14)) and P("0 0 15 7 0").matches(dt(2026, 7, 5))
          and P("0 0 15 7 0").matches(dt(2026, 7, 15)) and not P("0 0 15 7 0").matches(dt(2026, 6, 15)))
    check(f"{p}/day_rule/saturday_is_six", lambda: P("0 0 * * 6").matches(dt(2026, 6, 13)) and not P("0 0 * * 6").matches(dt(2026, 6, 14)))
    check(f"{p}/day_rule/time_still_required", lambda: not P("0 0 13 * 5").matches(dt(2026, 6, 12, 0, 1)) and not P("0 0 13 * 5").matches(dt(2026, 6, 12, 1, 0)))

    rng = random.Random(20261124)
    texts = [gen_text(rng, p_fault=0.45) for _ in range(400)]

    def model_pass() -> dict:
        res = {"validity": True, "sets": True, "flags": True, "text": True, "matches": True, "equality": True}
        good = []
        for text in texts:
            try:
                m = M(text)
            except MErr:
                m = None
            try:
                e = P(text)
            except E.CronParseError:
                e = None
            except _Timeout:
                raise
            except BaseException:  # noqa: BLE001 - neither parsed nor refused as stated
                res["validity"] = False
                continue
            if (m is None) != (e is None):
                res["validity"] = False
                continue
            if m is None:
                continue
            good.append((text, m, e))
            got = (e.minutes, e.hours, e.days, e.months, e.weekdays)
            if list(got) != m.sets:
                res["sets"] = False
            if (e.day_restricted, e.weekday_restricted) != (m.day_restricted, m.weekday_restricted):
                res["flags"] = False
            if e.text != " ".join(m.parts) or str(e) != " ".join(m.parts):
                res["text"] = False
            for _ in range(12):
                t = datetime(2024, 1, 1) + timedelta(minutes=rng.randrange(8 * 366 * 1440), seconds=rng.randrange(60))
                if rng.random() < 0.5:   # steer half of the instants onto selected values
                    t = t.replace(minute=rng.choice(sorted(m.minutes)), hour=rng.choice(sorted(m.hours)))
                if e.matches(t) != m.matches(t):
                    res["matches"] = False
        for _text, m, e in good:
            explicit = " ".join(part if part == "*" else ",".join(str(v) for v in sorted(s)) for part, s in zip(m.parts, m.sets, strict=True))
            other_text, other_m, other_e = rng.choice(good)
            if not (e == P(explicit)) or hash(e) != hash(P(explicit)) or (e == other_e) != (m.key() == other_m.key()):
                res["equality"] = False
        res["validity"] = res["validity"] and len(good) >= 100
        return res
    batch(f"{p}/model", ["validity", "sets", "flags", "text", "matches", "equality"], model_pass)


# --- schedule ---------------------------------------------------------------------------------------------------

def never(fn) -> bool:
    return raises(E.UnreachableSchedule, fn)


def schedule_checks() -> None:
    p = "schedule"
    check(f"{p}/strictness/next_seconds_on_selected", lambda: P("30 9 * * *").next(dt(2026, 1, 1, 9, 30, 15)) == dt(2026, 1, 2, 9, 30))
    check(f"{p}/strictness/next_just_before", lambda: P("30 9 * * *").next(dt(2026, 1, 1, 9, 29, 59, 999999)) == dt(2026, 1, 1, 9, 30))
    check(f"{p}/strictness/prev_on_selected", lambda: P("30 9 * * *").prev(dt(2026, 1, 1, 9, 30)) == dt(2025, 12, 31, 9, 30))
    check(f"{p}/strictness/prev_microsecond_after", lambda: P("30 9 * * *").prev(dt(2026, 1, 1, 9, 30, 0, 1)) == dt(2026, 1, 1, 9, 30))
    check(f"{p}/strictness/prev_seconds_after", lambda: P("30 9 * * *").prev(dt(2026, 1, 1, 9, 30, 59)) == dt(2026, 1, 1, 9, 30))
    check(f"{p}/strictness/prev_whole_minute", lambda: P("* * * * *").prev(dt(2026, 1, 1, 10, 0, 30)) == dt(2026, 1, 1, 10, 0)
          and P("* * * * *").prev(dt(2026, 1, 1, 10, 0, 30)).second == 0)
    check(f"{p}/strictness/next_whole_minute", lambda: P("* * * * *").next(dt(2026, 1, 1, 10, 0, 59, 999999)) == dt(2026, 1, 1, 10, 1)
          and P("* * * * *").next(dt(2026, 1, 1, 10, 0, 59, 999999)).microsecond == 0)
    check(f"{p}/strictness/occurrences_after_start", lambda: P("0 * * * *").occurrences(dt(2026, 1, 1, 10, 0), 2) == [dt(2026, 1, 1, 11), dt(2026, 1, 1, 12)]
          and P("0 * * * *").occurrences(dt(2026, 1, 1, 9, 59, 59), 2) == [dt(2026, 1, 1, 10), dt(2026, 1, 1, 11)]
          and P("0 * * * *").occurrences(dt(2026, 1, 1, 10, 0, 0, 500000), 1) == [dt(2026, 1, 1, 11)])

    off = timezone(timedelta(hours=5, minutes=30))
    e12 = "0 12 * * *"
    check(f"{p}/tz_preserved/next", lambda: P(e12).next(dt(2026, 1, 1, 13, 0, tzinfo=off)) == dt(2026, 1, 2, 12, 0, tzinfo=off)
          and P(e12).next(dt(2026, 1, 1, 13, 0, tzinfo=off)).utcoffset() == timedelta(hours=5, minutes=30))
    check(f"{p}/tz_preserved/prev", lambda: P(e12).prev(dt(2026, 1, 1, 13, 0, tzinfo=off)) == dt(2026, 1, 1, 12, 0, tzinfo=off)
          and P(e12).prev(dt(2026, 1, 1, 13, 0, tzinfo=off)).utcoffset() == timedelta(hours=5, minutes=30))
    check(f"{p}/tz_preserved/occurrences", lambda: P(e12).occurrences(dt(2026, 1, 1, 13, 0, tzinfo=off), 2)
          == [dt(2026, 1, 2, 12, 0, tzinfo=off), dt(2026, 1, 3, 12, 0, tzinfo=off)]
          and all(d.utcoffset() == timedelta(hours=5, minutes=30) for d in P(e12).occurrences(dt(2026, 1, 1, 13, 0, tzinfo=off), 2)))
    check(f"{p}/tz_preserved/between", lambda: P(e12).between(dt(2026, 1, 1, 0, 0, tzinfo=off), dt(2026, 1, 3, 0, 0, tzinfo=off))
          == [dt(2026, 1, 1, 12, 0, tzinfo=off), dt(2026, 1, 2, 12, 0, tzinfo=off)]
          and all(d.utcoffset() == timedelta(hours=5, minutes=30) for d in P(e12).between(dt(2026, 1, 1, 0, 0, tzinfo=off), dt(2026, 1, 3, 0, 0, tzinfo=off))))
    check(f"{p}/tz_preserved/naive_stays_naive", lambda: P(e12).prev(dt(2026, 1, 1, 13)).tzinfo is None
          and all(d.tzinfo is None for d in P(e12).occurrences(dt(2026, 1, 1, 13), 2) + P(e12).between(dt(2026, 1, 1), dt(2026, 1, 3))))

    for name, n in [("float_whole", 2.0), ("str", "3"), ("none", None), ("negative", -1), ("true", True), ("false", False),
                    ("list", [1]), ("float", 1.5)]:
        check(f"{p}/occurrences_args/{name}", lambda n=n: raises(ValueError, lambda: P("0 0 * * *").occurrences(dt(2026, 1, 1), n)))
    check(f"{p}/occurrences_args/zero_and_count", lambda: P("0 0 * * *").occurrences(dt(2026, 1, 1), 0) == []
          and len(P("0 0 * * *").occurrences(dt(2026, 1, 1), 7)) == 7 and isinstance(P("0 0 * * *").occurrences(dt(2026, 1, 1), 2), list))

    ten = "*/10 * * * *"
    check(f"{p}/between_bounds/half_open", lambda: P(ten).between(dt(2026, 1, 1, 10, 0), dt(2026, 1, 1, 10, 30))
          == [dt(2026, 1, 1, 10, 0), dt(2026, 1, 1, 10, 10), dt(2026, 1, 1, 10, 20)])
    check(f"{p}/between_bounds/microseconds", lambda: P(ten).between(dt(2026, 1, 1, 10, 0, 0, 1), dt(2026, 1, 1, 10, 20, 0, 1))
          == [dt(2026, 1, 1, 10, 10), dt(2026, 1, 1, 10, 20)])
    check(f"{p}/between_bounds/around_one", lambda: P(ten).between(dt(2026, 1, 1, 9, 59, 59), dt(2026, 1, 1, 10, 0, 1)) == [dt(2026, 1, 1, 10, 0)])
    check(f"{p}/between_bounds/empty_and_reversed", lambda: P(ten).between(dt(2026, 1, 1, 10, 0), dt(2026, 1, 1, 10, 0)) == []
          and P(ten).between(dt(2026, 1, 1, 10, 30), dt(2026, 1, 1, 10, 0)) == [] and P(ten).between(dt(2026, 1, 1, 10, 1), dt(2026, 1, 1, 10, 9)) == [])
    check(f"{p}/between_bounds/never_matching", lambda: P("0 0 31 2 *").between(dt(2026, 1, 1), dt(2040, 1, 1)) == []
          and P("0 0 31 4,6 *").between(dt(2026, 4, 30), dt(2026, 7, 2)) == [])
    check(f"{p}/between_bounds/days", lambda: P("0 0 31 * *").between(dt(2026, 1, 31), dt(2026, 8, 31))
          == [dt(2026, 1, 31), dt(2026, 3, 31), dt(2026, 5, 31), dt(2026, 7, 31)])

    # the system zone is America/New_York here (see main): 2026-03-08 02:00-02:59 does not exist there, 2026-11-01 01:00-01:59 twice
    check(f"{p}/no_system_zone/between_gap_wall", lambda: P("*/30 * * * *").between(dt(2026, 3, 8, 2, 0), dt(2026, 3, 8, 3, 0))
          == [dt(2026, 3, 8, 2, 0), dt(2026, 3, 8, 2, 30)])
    check(f"{p}/no_system_zone/next_prev_gap_wall", lambda: P("30 2 * * *").next(dt(2026, 3, 8, 1, 0)) == dt(2026, 3, 8, 2, 30)
          and P("30 2 * * *").prev(dt(2026, 3, 8, 3, 15)) == dt(2026, 3, 8, 2, 30))
    check(f"{p}/no_system_zone/occurrences_fold_wall", lambda: P("*/30 * * * *").occurrences(dt(2026, 11, 1, 0, 30), 4)
          == [dt(2026, 11, 1, 1, 0), dt(2026, 11, 1, 1, 30), dt(2026, 11, 1, 2, 0), dt(2026, 11, 1, 2, 30)])
    check(f"{p}/no_system_zone/between_fold_wall", lambda: P("*/30 * * * *").between(dt(2026, 11, 1, 0, 45), dt(2026, 11, 1, 2, 15))
          == [dt(2026, 11, 1, 1, 0), dt(2026, 11, 1, 1, 30), dt(2026, 11, 1, 2, 0)])

    for i, text in enumerate(["0 0 31 2,4 *", "* * 30-31 feb *", "0 0 31 feb,apr,jun,sep,nov *", "59 23 30,31 2 *"]):
        check(f"{p}/unreachable/next_{i}", lambda text=text: never(lambda: P(text).next(dt(2026, 1, 1))))
        check(f"{p}/unreachable/prev_{i}", lambda text=text: never(lambda: P(text).prev(dt(2026, 1, 1))))
        check(f"{p}/unreachable/occurrences_{i}", lambda text=text: never(lambda: P(text).occurrences(dt(2026, 1, 1), 3)))
    check(f"{p}/unreachable/class", lambda: issubclass(E.UnreachableSchedule, C.CronError) and not issubclass(E.UnreachableSchedule, E.CronParseError))
    check(f"{p}/unreachable/rare_is_reachable", lambda: P("0 0 31 1 *").next(dt(2026, 2, 1)) == dt(2027, 1, 31)
          and P("0 0 30 2,3 *").next(dt(2026, 1, 1)) == dt(2026, 3, 30))

    # 2026-02-01 is a Sunday, 2027-02-01 a Monday, 2026-04-26 the last Sunday of April
    check(f"{p}/or_rule_reachable/next", lambda: P("0 0 30 2 1").next(dt(2026, 1, 1)) == dt(2026, 2, 2))
    check(f"{p}/or_rule_reachable/prev", lambda: P("0 0 31 4 0").prev(dt(2026, 5, 1)) == dt(2026, 4, 26))
    check(f"{p}/or_rule_reachable/occurrences", lambda: P("0 0 30 2 mon").occurrences(dt(2026, 2, 1), 5)
          == [dt(2026, 2, 2), dt(2026, 2, 9), dt(2026, 2, 16), dt(2026, 2, 23), dt(2027, 2, 1)])

    leap = "0 0 29 2 *"
    check(f"{p}/leap/next_from_leap_day", lambda: P(leap).next(dt(2028, 2, 29)) == dt(2032, 2, 29))
    check(f"{p}/leap/next_just_before", lambda: P(leap).next(dt(2028, 2, 28, 23, 59, 59)) == dt(2028, 2, 29))
    check(f"{p}/leap/prev_over_2100", lambda: P(leap).prev(dt(2104, 2, 29)) == dt(2096, 2, 29) and P(leap).prev(dt(2100, 3, 1)) == dt(2096, 2, 29))
    check(f"{p}/leap/next_over_2100", lambda: P(leap).next(dt(2096, 2, 29)) == dt(2104, 2, 29))
    check(f"{p}/leap/prev_with_time", lambda: P("30 12 29 2 *").prev(dt(2028, 2, 29, 12, 30)) == dt(2024, 2, 29, 12, 30))
    check(f"{p}/leap/between", lambda: P(leap).between(dt(2026, 1, 1), dt(2040, 1, 1)) == [dt(2028, 2, 29), dt(2032, 2, 29), dt(2036, 2, 29)])

    check(f"{p}/fast/sparse_many", lambda: P("59 23 31 12 *").occurrences(dt(2026, 1, 1), 60) == [dt(y, 12, 31, 23, 59) for y in range(2026, 2086)])

    def prev_chain() -> bool:
        t, out = dt(2100, 1, 1), []
        for _ in range(20):
            t = P(leap).prev(t)
            out.append(t)
        return out == [dt(y, 2, 29) for y in range(2096, 2016, -4)]
    check(f"{p}/fast/leap_prev_many", prev_chain)
    check(f"{p}/fast/between_century", lambda: P(leap).between(dt(2026, 1, 1), dt(2126, 1, 1))
          == [dt(y, 2, 29) for y in range(2028, 2126, 4) if y != 2100])
    check(f"{p}/fast/between_never", lambda: P("0 0 30 2 *").between(dt(2026, 1, 1), dt(2326, 1, 1)) == [])

    rng = random.Random(20261125)
    texts = [gen_schedule_text(rng) for _ in range(90)] + SPARSE

    def same(fn, want_fn) -> bool:
        try:
            want = want_fn()
        except MNever:
            return never(fn)
        try:
            return fn() == want
        except _Timeout:
            raise
        except BaseException:  # noqa: BLE001
            return False

    def four(m: M, t: datetime) -> list:
        out, cur = [], t
        for _ in range(4):
            cur = m.next(cur)
            out.append(cur)
        return out

    def one_case(m: M, e, t: datetime, res: dict) -> None:
        if not same(lambda: e.next(t), lambda: m.next(t)):
            res["next"] = False
        if not same(lambda: e.prev(t), lambda: m.prev(t)):
            res["prev"] = False
        if not same(lambda: e.occurrences(t, 4), lambda: four(m, t)):
            res["occurrences"] = False
        for span in (timedelta(minutes=90), timedelta(days=1), timedelta(days=10), timedelta(days=100)):
            want = m.between(t, t + span)
            if want is not None and len(want) <= 150:
                try:
                    if e.between(t, t + span) != want:
                        res["between"] = False
                except _Timeout:
                    raise
                except BaseException:  # noqa: BLE001
                    res["between"] = False
                break

    def model_pass() -> dict:
        res = {"next": True, "prev": True, "occurrences": True, "between": True}
        for text in texts:
            m, e = M(text), P(text)
            for _ in range(3):
                one_case(m, e, random_instant(rng, m), res)
        return res
    batch(f"{p}/model", ["next", "prev", "occurrences", "between"], model_pass)


# --- zones ------------------------------------------------------------------------------------------------------

def transitions(tz, first_year: int, last_year: int) -> list[datetime]:
    """UTC instants at which the offset of `tz` changes."""
    out = []
    t = datetime(first_year, 1, 1, tzinfo=UTC)
    end = datetime(last_year + 1, 1, 1, tzinfo=UTC)
    prev = t.astimezone(tz).utcoffset()
    while t < end:
        nxt = t + timedelta(hours=6)
        off = nxt.astimezone(tz).utcoffset()
        if off != prev:
            lo = t
            while lo.astimezone(tz).utcoffset() == prev:
                lo += MIN
            out.append(lo)
            prev = off
        t = nxt
    return out


ZONE_MINUTES = ["*", "*/5", "*/15", "*/20", "0", "30", "15,45", "0-59/7", "59", "0,29,30,31", "45"]
ZONE_HOURS = ["*", "*", "*", "*/1", "0-23", "1", "2", "3", "0", "1-3", "*/2", "23", "0,1,2,3", "1,2"]
ZONE_WDAYS = ["*", "*", "*", "sun", "sat,sun", "0", "*/1", "mon-sat"]


def zones_checks() -> None:
    p = "zones"
    ny, berlin, tokyo = ZoneInfo("America/New_York"), ZoneInfo("Europe/Berlin"), ZoneInfo("Asia/Tokyo")
    lh, apia, troll = ZoneInfo("Australia/Lord_Howe"), ZoneInfo("Pacific/Apia"), ZoneInfo("Antarctica/Troll")
    nine = "0 9 * * *"

    check(f"{p}/result_tzinfo/next_tz", lambda: P(nine).next(utc(2026, 6, 1, 0, 0), tz=berlin).tzinfo is berlin)
    check(f"{p}/result_tzinfo/occurrences_tz", lambda: all(d.tzinfo is ny for d in P(nine).occurrences(utc(2026, 6, 1, 0, 0), 3, tz=ny))
          and len(P(nine).occurrences(utc(2026, 6, 1, 0, 0), 3, tz=ny)) == 3)
    check(f"{p}/result_tzinfo/between_tz", lambda: all(d.tzinfo is tokyo for d in P(nine).between(utc(2026, 6, 1), utc(2026, 6, 4), tz=tokyo))
          and len(P(nine).between(utc(2026, 6, 1), utc(2026, 6, 4), tz=tokyo)) == 3)
    check(f"{p}/result_tzinfo/own_zone", lambda: P(nine).next(dt(2026, 6, 1, 8, 0, tzinfo=ny)).tzinfo is ny
          and all(d.tzinfo is ny for d in P(nine).occurrences(dt(2026, 6, 1, 8, 0, tzinfo=ny), 2)))
    fixed = timezone(timedelta(hours=-3))
    check(f"{p}/result_tzinfo/fixed_offset", lambda: P(nine).next(utc(2026, 6, 1, 0, 0), tz=fixed).utcoffset() == timedelta(hours=-3)
          and inst(P(nine).next(utc(2026, 6, 1, 0, 0), tz=fixed)) == utc(2026, 6, 1, 12, 0))
    check(f"{p}/result_tzinfo/naive_stays_naive", lambda: P(nine).next(dt(2026, 6, 1)).tzinfo is None
          and all(d.tzinfo is None for d in P(nine).occurrences(dt(2026, 6, 1), 2) + P(nine).between(dt(2026, 6, 1), dt(2026, 6, 3))))

    check(f"{p}/input_conversion/other_zone", lambda: inst(P(nine).next(dt(2026, 6, 1, 2, 0, tzinfo=ny), tz=berlin)) == utc(2026, 6, 1, 7, 0))
    check(f"{p}/input_conversion/other_zone_strict", lambda: inst(P(nine).next(dt(2026, 6, 1, 3, 0, tzinfo=ny), tz=berlin)) == utc(2026, 6, 2, 7, 0))
    check(f"{p}/input_conversion/naive_is_wall_clock", lambda: inst(P(nine).next(dt(2026, 6, 1, 8, 59, 30), tz=berlin)) == utc(2026, 6, 1, 7, 0)
          and inst(P(nine).next(dt(2026, 6, 1, 9, 0), tz=berlin)) == utc(2026, 6, 2, 7, 0))
    check(f"{p}/input_conversion/occurrences_naive", lambda: inst(P("0 */12 * * *").occurrences(dt(2026, 1, 1, 0, 0), 3, tz=tokyo))
          == [utc(2026, 1, 1, 3, 0), utc(2026, 1, 1, 15, 0), utc(2026, 1, 2, 3, 0)])
    check(f"{p}/input_conversion/wall_fields", lambda: (lambda r: (r.hour, r.minute, r.day) == (9, 0, 2))(P(nine).next(utc(2026, 6, 1, 0, 0), tz=tokyo)))

    # New York 2026-03-08: 02:00 EST -> 03:00 EDT at 07:00Z
    check(f"{p}/gap/many_minutes_once", lambda: inst(P("0,15,30,45 2 * * *").occurrences(utc(2026, 3, 8, 6, 0), 2, tz=ny))
          == [utc(2026, 3, 8, 7, 0), utc(2026, 3, 9, 6, 0)])
    check(f"{p}/gap/gap_and_its_end", lambda: inst(P("*/15 2-3 * * *").occurrences(utc(2026, 3, 8, 6, 0), 3, tz=ny))
          == [utc(2026, 3, 8, 7, 0), utc(2026, 3, 8, 7, 15), utc(2026, 3, 8, 7, 30)])
    check(f"{p}/gap/last_minute", lambda: inst(P("59 2 * * *").next(utc(2026, 3, 8, 6, 59), tz=ny)) == utc(2026, 3, 8, 7, 0)
          and inst(P("59 2 * * *").next(utc(2026, 3, 8, 7, 0), tz=ny)) == utc(2026, 3, 9, 6, 59))
    check(f"{p}/gap/between_once", lambda: inst(P("*/20 2 * * *").between(utc(2026, 3, 8, 6, 0), utc(2026, 3, 8, 9, 0), tz=ny)) == [utc(2026, 3, 8, 7, 0)])
    check(f"{p}/gap/weekday", lambda: inst(P("30 2 * * sun").next(utc(2026, 3, 7, 12, 0), tz=ny)) == utc(2026, 3, 8, 7, 0))
    check(f"{p}/gap/berlin", lambda: inst(P("15,45 2 * * *").occurrences(utc(2026, 3, 28, 12, 0), 2, tz=berlin))
          == [utc(2026, 3, 29, 1, 0), utc(2026, 3, 30, 0, 15)])
    check(f"{p}/gap/before_is_untouched", lambda: inst(P("30 1 * * *").next(utc(2026, 3, 8, 5, 0), tz=ny)) == utc(2026, 3, 8, 6, 30))

    # New York 2026-11-01: 02:00 EDT -> 01:00 EST at 06:00Z; 01:00-01:59 is 05:00-05:59Z and again 06:00-06:59Z
    check(f"{p}/fold/hour_star_twice", lambda: inst(P("15 * * * *").occurrences(utc(2026, 11, 1, 4, 30), 4, tz=ny))
          == [utc(2026, 11, 1, 5, 15), utc(2026, 11, 1, 6, 15), utc(2026, 11, 1, 7, 15), utc(2026, 11, 1, 8, 15)])
    check(f"{p}/fold/star_step_once", lambda: inst(P("15 */1 * * *").occurrences(utc(2026, 11, 1, 4, 30), 3, tz=ny))
          == [utc(2026, 11, 1, 5, 15), utc(2026, 11, 1, 7, 15), utc(2026, 11, 1, 8, 15)])
    check(f"{p}/fold/fixed_hour_skips_second_pass", lambda: inst(P("15 1 * * *").next(utc(2026, 11, 1, 5, 15), tz=ny)) == utc(2026, 11, 2, 6, 15))
    check(f"{p}/fold/hour_list_once", lambda: inst(P("15 1,2 * * *").occurrences(utc(2026, 11, 1, 0, 0), 2, tz=ny))
          == [utc(2026, 11, 1, 5, 15), utc(2026, 11, 1, 7, 15)])
    check(f"{p}/fold/start_in_second_pass", lambda: inst(P("*/30 * * * *").next(utc(2026, 11, 1, 6, 0), tz=ny)) == utc(2026, 11, 1, 6, 30))
    check(f"{p}/fold/aware_fold_input", lambda: inst(P("*/30 * * * *").next(dt(2026, 11, 1, 1, 10, tzinfo=ny, fold=1))) == utc(2026, 11, 1, 6, 30)
          and inst(P("*/30 * * * *").next(dt(2026, 11, 1, 1, 10, tzinfo=ny, fold=0))) == utc(2026, 11, 1, 5, 30))
    check(f"{p}/fold/between_fixed_hour", lambda: inst(P("30 1 * * *").between(utc(2026, 11, 1, 5, 0), utc(2026, 11, 1, 8, 0), tz=ny)) == [utc(2026, 11, 1, 5, 30)])
    check(f"{p}/fold/distinct_instants", lambda: (lambda got: len(set(inst(got))) == 8 and inst(got) == sorted(inst(got)))(
        P("*/20 * * * *").occurrences(utc(2026, 11, 1, 4, 50), 8, tz=ny)))

    # Lord Howe: 2026-10-04 02:00 +10:30 -> 02:30 +11 at 2026-10-03 15:30Z; 2026-04-05 02:00 +11 -> 01:30 +10:30 at 2026-04-04 15:00Z
    check(f"{p}/half_hour_dst/gap", lambda: inst(P("15 2 * * *").next(utc(2026, 10, 3, 12, 0), tz=lh)) == utc(2026, 10, 3, 15, 30))
    check(f"{p}/half_hour_dst/gap_and_its_end", lambda: inst(P("0,10,20,30 2 * * *").occurrences(utc(2026, 10, 3, 12, 0), 2, tz=lh))
          == [utc(2026, 10, 3, 15, 30), utc(2026, 10, 4, 15, 0)])
    check(f"{p}/half_hour_dst/fold_twice", lambda: inst(P("45 * * * *").occurrences(utc(2026, 4, 4, 14, 0), 3, tz=lh))
          == [utc(2026, 4, 4, 14, 45), utc(2026, 4, 4, 15, 15), utc(2026, 4, 4, 16, 15)])
    check(f"{p}/half_hour_dst/fold_once", lambda: inst(P("45 1 * * *").occurrences(utc(2026, 4, 4, 14, 0), 2, tz=lh))
          == [utc(2026, 4, 4, 14, 45), utc(2026, 4, 5, 15, 15)])

    # Troll: 2026-03-29 01:00 +0 -> 03:00 +2 at 01:00Z; 2026-10-25 03:00 +2 -> 01:00 +0 at 01:00Z (01:00-02:59 twice)
    check(f"{p}/two_hour_dst/fold_twice", lambda: inst(P("0 * * * *").occurrences(utc(2026, 10, 25, 0, 30), 3, tz=troll))
          == [utc(2026, 10, 25, 1, 0), utc(2026, 10, 25, 2, 0), utc(2026, 10, 25, 3, 0)])
    check(f"{p}/two_hour_dst/fold_once", lambda: inst(P("0 1,2,3 * * *").occurrences(utc(2026, 10, 24, 22, 30), 4, tz=troll))
          == [utc(2026, 10, 24, 23, 0), utc(2026, 10, 25, 0, 0), utc(2026, 10, 25, 3, 0), utc(2026, 10, 26, 1, 0)])
    check(f"{p}/two_hour_dst/gap", lambda: inst(P("30 1,2 * * *").occurrences(utc(2026, 3, 29, 0, 0), 2, tz=troll))
          == [utc(2026, 3, 29, 1, 0), utc(2026, 3, 29, 23, 30)])

    # Apia skipped 2011-12-30: 2011-12-29 24:00 -10 -> 2011-12-31 00:00 +14 at 2011-12-30 10:00Z
    check(f"{p}/long_gap/skipped_day", lambda: inst(P("0 12 * * *").occurrences(utc(2011, 12, 29, 23, 0), 2, tz=apia))
          == [utc(2011, 12, 30, 10, 0), utc(2011, 12, 30, 22, 0)])

    hourly = "0 * * * *"
    half = "*/30 * * * *"
    check(f"{p}/between_tz/mixed_bounds", lambda: inst(P(hourly).between(utc(2026, 6, 1, 0, 0), dt(2026, 6, 1, 12, 0), tz=tokyo))
          == [utc(2026, 6, 1, 0, 0), utc(2026, 6, 1, 1, 0), utc(2026, 6, 1, 2, 0)])
    check(f"{p}/between_tz/naive_over_gap", lambda: inst(P(half).between(dt(2026, 3, 8, 1, 0), dt(2026, 3, 8, 4, 0), tz=ny))
          == [utc(2026, 3, 8, 6, 0), utc(2026, 3, 8, 6, 30), utc(2026, 3, 8, 7, 0), utc(2026, 3, 8, 7, 30)])
    check(f"{p}/between_tz/end_in_fold", lambda: inst(P(half).between(utc(2026, 11, 1, 5, 30), utc(2026, 11, 1, 6, 30), tz=ny))
          == [utc(2026, 11, 1, 5, 30), utc(2026, 11, 1, 6, 0)])
    check(f"{p}/between_tz/same_instant_is_empty", lambda: P(hourly).between(dt(2026, 6, 1, 12, 0, tzinfo=tokyo), utc(2026, 6, 1, 3, 0), tz=tokyo) == [])
    check(f"{p}/between_tz/own_zone", lambda: inst(P(hourly).between(dt(2026, 6, 1, 8, 30, tzinfo=ny), dt(2026, 6, 1, 11, 0, tzinfo=ny)))
          == [utc(2026, 6, 1, 13, 0), utc(2026, 6, 1, 14, 0)])

    check(f"{p}/between_tz/zone_bounds_before_fold", lambda: inst(P(half).between(dt(2026, 11, 1, 0, 30, tzinfo=ny), dt(2026, 11, 1, 1, 45, tzinfo=ny)))
          == [utc(2026, 11, 1, 4, 30), utc(2026, 11, 1, 5, 0), utc(2026, 11, 1, 5, 30)])
    check(f"{p}/between_tz/zone_bounds_across_fold", lambda: inst(P(half).between(dt(2026, 11, 1, 1, 45, tzinfo=ny), dt(2026, 11, 1, 1, 15, tzinfo=ny, fold=1)))
          == [utc(2026, 11, 1, 6, 0)])
    check(f"{p}/between_tz/zone_bounds_with_tz", lambda: inst(P(half).between(dt(2026, 11, 1, 0, 30, tzinfo=ny), dt(2026, 11, 1, 1, 45, tzinfo=ny), tz=ny))
          == [utc(2026, 11, 1, 4, 30), utc(2026, 11, 1, 5, 0), utc(2026, 11, 1, 5, 30)])

    check(f"{p}/prev_wall_clock/over_gap", lambda: (lambda r: r.replace(tzinfo=None) == dt(2026, 3, 8, 2, 30) and r.tzinfo is ny)(
        P("30 2 * * *").prev(dt(2026, 3, 8, 3, 10, tzinfo=ny))))
    check(f"{p}/prev_wall_clock/in_fold", lambda: P("30 1 * * *").prev(dt(2026, 11, 1, 1, 45, tzinfo=ny, fold=1)).replace(tzinfo=None) == dt(2026, 11, 1, 1, 30))
    check(f"{p}/prev_wall_clock/matches", lambda: P("30 2 * * *").matches(dt(2026, 3, 8, 2, 30, tzinfo=ny)) and not P("30 2 * * *").matches(dt(2026, 3, 8, 3, 0, tzinfo=ny)))
    check(f"{p}/prev_wall_clock/naive", lambda: P("30 2 * * *").prev(dt(2026, 3, 8, 3, 10)) == dt(2026, 3, 8, 2, 30))

    check(f"{p}/unreachable_tz/next", lambda: never(lambda: P("0 0 30 2 *").next(utc(2026, 1, 1), tz=ny)))
    check(f"{p}/unreachable_tz/occurrences", lambda: never(lambda: P("0 0 31 4 *").occurrences(utc(2026, 1, 1), 2, tz=berlin)))
    check(f"{p}/unreachable_tz/own_zone", lambda: never(lambda: P("0 0 30 2 *").next(dt(2026, 1, 1, tzinfo=ny))))
    check(f"{p}/unreachable_tz/between", lambda: P("0 0 30 2 *").between(utc(2026, 1, 1), utc(2028, 1, 1), tz=ny) == [])

    check(f"{p}/fast/leap_in_zone", lambda: inst(P("0 0 29 2 *").next(utc(2026, 3, 1), tz=ny)) == utc(2028, 2, 29, 5, 0))
    check(f"{p}/fast/sparse_in_zone", lambda: inst(P("59 23 31 12 *").occurrences(utc(2026, 1, 1), 20, tz=berlin))
          == [utc(y, 12, 31, 22, 59) for y in range(2026, 2046)])

    for name, text, want in [("range_end", "5-7", {0, 5, 6}), ("full", "0-7", {0, 1, 2, 3, 4, 5, 6}), ("from_two", "7/2", {0}),
                             ("stepped_hit", "3-7/2", {0, 3, 5}), ("stepped_miss", "2-7/2", {2, 4, 6}), ("short_range", "6-7", {0, 6}),
                             ("one_value_range", "7-7", {0}), ("name_to_seven", "fri-7", {0, 5, 6}), ("list", "1,7", {0, 1}),
                             ("one_to_seven", "1-7", {0, 1, 2, 3, 4, 5, 6}), ("list_of_both", "0,7", {0})]:
        check(f"{p}/weekday7/{name}", lambda text=text, want=want: field_of(text, 4) == frozenset(want))
    check(f"{p}/weekday7/equal", lambda: P("0 0 * * 1-7") == P("0 0 * * 0-6") and P("0 0 * * 4-7") == P("0 0 * * thu,fri,sat,sun"))
    check(f"{p}/weekday7/matches_and_prev", lambda: P("0 0 * * 4-7").matches(dt(2026, 11, 1)) and P("0 0 * * 5-7").prev(dt(2026, 11, 2)) == dt(2026, 11, 1))
    check(f"{p}/weekday7/still_bounded", lambda: bad_field("5-8", 4) and bad_field("8/1", 4) and bad_field("8", 4))
    check(f"{p}/weekday7/text_and_flag", lambda: P("0 0 * * 5-7").text == "0 0 * * 5-7" and P("0 0 * * 0-7").weekday_restricted is True)

    rng = random.Random(20261126)
    zones = [ny, berlin, lh, troll, ZoneInfo("America/St_Johns"), ZoneInfo("Pacific/Chatham"), ZoneInfo("Europe/Dublin"), tokyo,
             ZoneInfo("Asia/Kathmandu"), UTC, timezone(timedelta(hours=5, minutes=30)), timezone(timedelta(hours=-3))]
    cases = []
    for tz in zones:
        jumps = transitions(tz, 2024, 2028) if isinstance(tz, ZoneInfo) else []
        for _ in range(9 if jumps else 3):
            if jumps and rng.random() < 0.85:
                after = rng.choice(jumps) + timedelta(minutes=rng.randrange(-200, 200), seconds=rng.choice([0, 0, 30]))
            else:
                after = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(minutes=rng.randrange(5 * 365 * 1440))
            text = " ".join([rng.choice(ZONE_MINUTES), rng.choice(ZONE_HOURS), "*", "*", rng.choice(ZONE_WDAYS)])
            cases.append((tz, after, text))

    def model_pass() -> dict:
        res = {"next": True, "occurrences": True, "between": True}
        for tz, after, text in cases:
            m, e = M(text), P(text)
            want = m.z_next(after, tz, 5)
            try:
                if inst(e.next(after, tz=tz)) != want[0]:
                    res["next"] = False
            except _Timeout:
                raise
            except BaseException:  # noqa: BLE001
                res["next"] = False
            try:
                if inst(e.occurrences(after.astimezone(tz), 5)) != want:
                    res["occurrences"] = False
            except _Timeout:
                raise
            except BaseException:  # noqa: BLE001
                res["occurrences"] = False
            end = after + timedelta(minutes=rng.choice([45, 120, 300, 480]))
            between = m.z_between(after, end, tz)
            if len(between) <= 150:
                try:
                    if inst(e.between(after, end, tz=tz)) != between:
                        res["between"] = False
                except _Timeout:
                    raise
                except BaseException:  # noqa: BLE001
                    res["between"] = False
        return res
    batch(f"{p}/model", ["next", "occurrences", "between"], model_pass, seconds=60)


def main() -> None:
    global C, E, F
    workspace, step = sys.argv[1], sys.argv[2]
    sys.path.insert(0, workspace)
    # README of the package: "the library never reads the system clock or the system time zone". A system zone with
    # transitions makes a use of it visible (`schedule/no_system_zone`) and the suite the same on every machine.
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    signal.signal(signal.SIGALRM, _alarm)
    error = None
    try:
        import cronspec
        import cronspec.errors
        import cronspec.fields
        C, E, F = cronspec, cronspec.errors, cronspec.fields
    except BaseException as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    if error is None:
        try:
            parse_checks()
            if STEPS.index(step) >= 1:
                schedule_checks()
            if STEPS.index(step) >= 2:
                zones_checks()
        except BaseException as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    print(json.dumps({"checks": CHECKS, "notes": NOTES, "error": error}))


if __name__ == "__main__":
    main()
