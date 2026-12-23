"""The only place that reads the clock, so tests can set the time."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")
_fixed: datetime | None = None


def now() -> datetime:
    return _fixed or datetime.now(UTC)


def today() -> date:
    return now().astimezone(INDIA).date()


def set_for_tests(value: datetime | None) -> None:
    global _fixed
    _fixed = value
