Two requests for the `cronspec` package at `/app`:

**A. Time zones.** The scheduler runs jobs for users in different zones. `next`, `occurrences`
and `between` gain an optional keyword `tz: datetime.tzinfo | None = None` (in practice a
`zoneinfo.ZoneInfo`), and the expression is evaluated against the *wall clock* of a zone:

- Naive datetimes without `tz` behave exactly as before (naive wall-clock arithmetic).
- Otherwise the zone is `tz`, or the datetime's own `tzinfo` when `tz` is `None`. A naive
  datetime given with `tz` is a wall-clock time in that zone; an aware datetime is converted
  to the zone first (so a UTC input is fine). Results are aware datetimes whose `tzinfo` is
  the zone, strictly after the input *as instants*, and consecutive calls never return the
  same instant twice. `between` keeps its `start <= t < end` contract, compared as instants.
- Skipped wall-clock times (clocks go forward, e.g. 02:00-02:59 on 2026-03-08 in
  `America/New_York`): a selected minute that does not exist fires at the first instant
  after the gap (03:00 EDT that day). Several selected minutes that fall into the same gap,
  or into the gap and onto its end, produce a single firing at that instant.
- Repeated wall-clock times (clocks go back, e.g. 01:00-01:59 occurs twice on 2026-11-01 in
  `America/New_York`): if the expression's hour field is exactly `*` (an interval-style
  schedule like `*/30 * * * *`), each selected minute fires on both passes, in instant order.
  Otherwise (a fixed hour such as `30 1 * * *`) it fires once, on the first pass.
- `prev` and `matches` are unchanged (wall clock only, no `tz`).
- Zones without transitions (`Asia/Tokyo`, `UTC`, fixed offsets) simply yield aware results.

**B. Bug fix.** `CronExpr.parse("0 0 * * 5-7")` never fires on Sundays: `7` is only turned
into Sunday when it stands alone, so ranges and steps ending in `7` (`5-7`, `7/1`) leave a `7`
in `weekdays`, which `matches` never produces. `weekdays` must never contain `7`; every form
that selects `7` selects `0` instead (`7/n` selects Sunday alone, like `7`), and
`CronExpr.parse("0 0 * * 5-7") == CronExpr.parse("0 0 * * 0,5,6")`.

Keep all previous behaviour working (`tzdata` is installed, so `zoneinfo` works). Hidden tests
cover both requests and re-run the previous steps' tests.

---
*Note:* this request continues work on an existing codebase. The previous request(s) have already been worked on by another developer; their changes are in the repository as you find it. Review the code before extending it.

For reference, these were the previous requests, in order:

Request 1:

> You are working in the `cronspec` repository at `/app` (read `README.md` first).
>
> Implement parsing and matching of five-field cron expressions. `cronspec/fields.py` and
> `cronspec/expr.py` are skeletons that raise `NotImplementedError`. Required behaviour:
>
> **Fields** (`parse_field(text, lo, hi, names=None, field="field") -> frozenset[int]`):
>
> - A field is a comma-separated list of items. An item is `*`, a single value, a range `a-b`
>   (inclusive), or any of those followed by `/n` for a step: `*/n`, `a-b/n`, and `a/n`, which
>   means "from `a` to the field's maximum in steps of `n`".
> - Values are integers within `lo..hi`, or, when `names` is given, symbolic names
>   (case-insensitive: `jan`..`dec` for months, `sun`..`sat` for weekdays). Names can be used
>   wherever a number can. In the weekday field `7` also means Sunday, the same as `0`.
> - Errors raise `CronParseError` (new, subclass of `CronError` in `cronspec/errors.py`): an
>   empty field or list item, a value outside the range, an unknown name, a step that is not
>   a positive integer, or a reversed range such as `10-5` (so `sat-sun` is reversed too).
>
> **Expressions** (`CronExpr.parse(text) -> CronExpr`):
>
> - Exactly five fields (minute 0-59, hour 0-23, day-of-month 1-31, month 1-12,
>   day-of-week 0-6) separated by one or more spaces or tabs; leading and trailing whitespace
>   is ignored. Anything else raises `CronParseError`. A non-`str` argument raises `TypeError`.
> - The macros `@yearly`/`@annually` (`0 0 1 1 *`), `@monthly` (`0 0 1 * *`), `@weekly`
>   (`0 0 * * 0`), `@daily`/`@midnight` (`0 0 * * *`) and `@hourly` (`0 * * * *`) are accepted,
>   case-insensitively, and parse exactly like their expansions.
> - Attributes `minutes`, `hours`, `days`, `months`, `weekdays` are `frozenset[int]`;
>   `day_restricted` and `weekday_restricted` are `True` unless that field is exactly `*`.
>   Add a `text` attribute holding the five fields joined by single spaces (macros expanded),
>   returned by `str(expr)`. Two expressions compare equal when their five sets and two flags
>   are equal, regardless of the text they were parsed from, so
>   `CronExpr.parse("@daily") == CronExpr.parse("0  0 * * *")`.
>
> **Matching** (`expr.matches(dt: datetime) -> bool`):
>
> - Minute, hour and month of `dt` must be selected. Seconds, microseconds and `tzinfo` are
>   ignored; `dt.weekday()` is Monday-based, cron's weekday is Sunday-based (`0`).
> - Day rule, as in Vixie cron: if both the day-of-month and the day-of-week field are
>   restricted, the day matches when *either* selects it; otherwise both must select it (an
>   unrestricted field selects every day).
>
> Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
> import `cronspec` from `/app` and exercise exactly the behaviour above.

Request 2:

> The `cronspec` package at `/app` can parse and match expressions. The scheduler now needs
> to compute occurrences. Add the following methods to `CronExpr` in `cronspec/expr.py`.
> Existing behaviour must keep working.
>
> - `next(after: datetime) -> datetime`: the earliest whole minute (seconds and microseconds
>   zero) that is selected by the expression and is strictly after `after`. The result has the
>   same `tzinfo` as `after` (naive in, naive out); compute on the wall clock.
> - `prev(before: datetime) -> datetime`: the latest selected whole minute strictly before
>   `before`.
> - `occurrences(start: datetime, n: int) -> list[datetime]`: the first `n` selected minutes
>   strictly after `start`, in order (`n == 0` gives `[]`). `n` must be a non-negative `int`
>   (booleans are not ints here), otherwise `ValueError`.
> - `between(start: datetime, end: datetime) -> list[datetime]`: every selected minute `t` with
>   `start <= t < end`, in order; `start >= end` gives `[]`.
>
> Some expressions never match, e.g. `0 0 30 2 *` (30 February) or `0 0 31 4,6,9,11 *`.
> `next`, `prev` and `occurrences` must detect this and raise `UnreachableSchedule` (new,
> subclass of `CronError` in `cronspec/errors.py`) instead of looping forever. Every
> satisfiable expression matches within eight years of any instant (29 February is the slowest
> case: 2096 then 2104), so a search may stop after that span. `between` never raises
> `UnreachableSchedule`; it returns what lies in the range, possibly `[]`.
>
> Expressions like `0 0 29 2 *` are legitimate and the search must stay fast: do not scan
> minute by minute across years; skip whole days (and hours) that cannot match.
>
> Hidden tests cover this step and re-run the previous step's tests.
