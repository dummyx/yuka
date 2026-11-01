from cronspec import CronError, CronExpr
from cronspec.fields import FIELD_SPECS, MONTH_NAMES, WEEKDAY_NAMES


def test_package_layout():
    assert issubclass(CronError, Exception)
    assert CronExpr.__dataclass_fields__  # a frozen dataclass
    assert [spec[0] for spec in FIELD_SPECS] == ["minute", "hour", "day", "month", "weekday"]
    assert MONTH_NAMES["dec"] == 12 and WEEKDAY_NAMES["sat"] == 6
