"""Parsing of individual cron fields into sets of allowed integers."""

from __future__ import annotations

from .errors import CronParseError

MONTH_NAMES = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1
    )
}
WEEKDAY_NAMES = {name: number for number, name in enumerate(("sun", "mon", "tue", "wed", "thu", "fri", "sat"))}

# (field name, lowest value, highest value, symbolic names) in expression order
FIELD_SPECS = (
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day", 1, 31, None),
    ("month", 1, 12, MONTH_NAMES),
    ("weekday", 0, 6, WEEKDAY_NAMES),
)

SUNDAY_ALIAS = 7  # cron accepts 7 for Sunday in the weekday field


def _is_int(token: str) -> bool:
    return token.isascii() and token.isdigit()


def parse_value(token: str, lo: int, hi: int, names: dict[str, int] | None, field: str) -> int:
    """One number or symbolic name, range-checked."""
    if names and token.lower() in names:
        return names[token.lower()]
    if not _is_int(token):
        raise CronParseError(f"{field}: invalid value {token!r}")
    value = int(token)
    top = hi + 1 if field == "weekday" else hi
    if not lo <= value <= top:
        raise CronParseError(f"{field}: {value} is outside {lo}-{top}")
    return value


def parse_field(text: str, lo: int, hi: int, names: dict[str, int] | None = None, field: str = "field") -> frozenset[int]:
    """Return the set of values selected by one cron field. See README.md."""
    if not text:
        raise CronParseError(f"{field}: empty field")
    values: set[int] = set()
    for item in text.split(","):
        if not item:
            raise CronParseError(f"{field}: empty list item in {text!r}")
        spec, has_step, step_text = item.partition("/")
        step = 1
        if has_step:
            if not _is_int(step_text) or int(step_text) < 1:
                raise CronParseError(f"{field}: invalid step in {item!r}")
            step = int(step_text)
        if spec == "*":
            start, end = lo, hi
        elif "-" in spec:
            first, _, last = spec.partition("-")
            start = parse_value(first, lo, hi, names, field)
            end = parse_value(last, lo, hi, names, field)
            if start > end:
                raise CronParseError(f"{field}: reversed range {spec!r}")
        else:
            start = parse_value(spec, lo, hi, names, field)
            end = hi if has_step else start
            if field == "weekday" and start == SUNDAY_ALIAS:
                end = SUNDAY_ALIAS  # ``7/n`` is Sunday alone, like ``7``
        values.update(range(start, end + 1, step))
    if field == "weekday" and SUNDAY_ALIAS in values:
        values.discard(SUNDAY_ALIAS)
        values.add(0)
    return frozenset(values)
