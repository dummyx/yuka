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
