"""Exception hierarchy for the cronspec package."""


class CronError(Exception):
    """Base class for all cronspec errors."""


class CronParseError(CronError):
    """The text is not a valid five-field cron expression."""


class UnreachableSchedule(CronError):
    """The expression never matches any date (for example ``0 0 30 2 *``)."""
