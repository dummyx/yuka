The `cronspec` package at `/app` can parse and match expressions. The scheduler now needs
to compute occurrences. Add the following methods to `CronExpr` in `cronspec/expr.py`.
Existing behaviour must keep working.

- `next(after: datetime) -> datetime`: the earliest whole minute (seconds and microseconds
  zero) that is selected by the expression and is strictly after `after`. The result has the
  same `tzinfo` as `after` (naive in, naive out); compute on the wall clock.
- `prev(before: datetime) -> datetime`: the latest selected whole minute strictly before
  `before`.
- `occurrences(start: datetime, n: int) -> list[datetime]`: the first `n` selected minutes
  strictly after `start`, in order (`n == 0` gives `[]`). `n` must be a non-negative `int`
  (booleans are not ints here), otherwise `ValueError`.
- `between(start: datetime, end: datetime) -> list[datetime]`: every selected minute `t` with
  `start <= t < end`, in order; `start >= end` gives `[]`.

Some expressions never match, e.g. `0 0 30 2 *` (30 February) or `0 0 31 4,6,9,11 *`.
`next`, `prev` and `occurrences` must detect this and raise `UnreachableSchedule` (new,
subclass of `CronError` in `cronspec/errors.py`) instead of looping forever. Every
satisfiable expression matches within eight years of any instant (29 February is the slowest
case: 2096 then 2104), so a search may stop after that span. `between` never raises
`UnreachableSchedule`; it returns what lies in the range, possibly `[]`.

Expressions like `0 0 29 2 *` are legitimate and the search must stay fast: do not scan
minute by minute across years; skip whole days (and hours) that cannot match.

Hidden tests cover this step and re-run the previous step's tests.
