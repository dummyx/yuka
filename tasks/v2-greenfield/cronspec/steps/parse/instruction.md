You are working in the `cronspec` repository at `/app` (read `README.md` first).

Implement parsing and matching of five-field cron expressions. `cronspec/fields.py` and
`cronspec/expr.py` are skeletons that raise `NotImplementedError`. Required behaviour:

**Fields** (`parse_field(text, lo, hi, names=None, field="field") -> frozenset[int]`):

- A field is a comma-separated list of items. An item is `*`, a single value, a range `a-b`
  (inclusive), or any of those followed by `/n` for a step: `*/n`, `a-b/n`, and `a/n`, which
  means "from `a` to the field's maximum in steps of `n`".
- Values are integers within `lo..hi`, or, when `names` is given, symbolic names
  (case-insensitive: `jan`..`dec` for months, `sun`..`sat` for weekdays). Names can be used
  wherever a number can. In the weekday field `7` also means Sunday, the same as `0`.
- Errors raise `CronParseError` (new, subclass of `CronError` in `cronspec/errors.py`): an
  empty field or list item, a value outside the range, an unknown name, a step that is not
  a positive integer, or a reversed range such as `10-5` (so `sat-sun` is reversed too).

**Expressions** (`CronExpr.parse(text) -> CronExpr`):

- Exactly five fields (minute 0-59, hour 0-23, day-of-month 1-31, month 1-12,
  day-of-week 0-6) separated by one or more spaces or tabs; leading and trailing whitespace
  is ignored. Anything else raises `CronParseError`. A non-`str` argument raises `TypeError`.
- The macros `@yearly`/`@annually` (`0 0 1 1 *`), `@monthly` (`0 0 1 * *`), `@weekly`
  (`0 0 * * 0`), `@daily`/`@midnight` (`0 0 * * *`) and `@hourly` (`0 * * * *`) are accepted,
  case-insensitively, and parse exactly like their expansions.
- Attributes `minutes`, `hours`, `days`, `months`, `weekdays` are `frozenset[int]`;
  `day_restricted` and `weekday_restricted` are `True` unless that field is exactly `*`.
  Add a `text` attribute holding the five fields joined by single spaces (macros expanded),
  returned by `str(expr)`. Two expressions compare equal when their five sets and two flags
  are equal, regardless of the text they were parsed from, so
  `CronExpr.parse("@daily") == CronExpr.parse("0  0 * * *")`.

**Matching** (`expr.matches(dt: datetime) -> bool`):

- Minute, hour and month of `dt` must be selected. Seconds, microseconds and `tzinfo` are
  ignored; `dt.weekday()` is Monday-based, cron's weekday is Sunday-based (`0`).
- Day rule, as in Vixie cron: if both the day-of-month and the day-of-week field are
  restricted, the day matches when *either* selects it; otherwise both must select it (an
  unrestricted field selects every day).

Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
import `cronspec` from `/app` and exercise exactly the behaviour above.
